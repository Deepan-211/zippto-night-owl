"""M1: Audit raw Zippto Night Owl CSVs, apply cleaning rules, and export clean DuckDB/Parquet tables."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import duckdb

from src.config import (
    ALLOWED_STATUSES,
    CANONICAL_CITIES,
    DATA_DIR as OUT_DATA_DIR,
    DATA_END_DATE,
    DATA_START_DATE,
    DATASET_DIR as DATA_DIR,
    LAUNCH_START_DATE,
    LAUNCH_TIMESTAMP_IST,
    OUT_DIR,
    load_cost_config,
)

logger = logging.getLogger(__name__)

CITY_CANONICAL_SQL = """
CASE
    WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
    WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
    WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
    WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
    ELSE TRIM(city)
END
"""

TIMESTAMP_IST_SQL = """
CASE
    WHEN created_at LIKE '%Z'
        THEN CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes'
    ELSE CAST(created_at AS TIMESTAMP)
END
"""


def build_clean_dataset() -> dict:
    """Audit raw orders, persist cleaned DuckDB views/tables + Parquet, and return audit metrics."""
    cost_cfg = load_cost_config()
    OUT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = OUT_DATA_DIR / "zippto.duckdb"
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))

    # Load dimension and cost tables
    for tbl in ["customers", "experiment_assignment", "stores", "riders", "cost_rider_by_hour"]:
        con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM read_csv_auto('{DATA_DIR / (tbl + '.csv')}');")

    # Stage 0: Raw orders with parsed types + normalized city + IST timestamp
    con.execute(f"""
        CREATE TABLE orders_raw AS
        SELECT
            order_id,
            customer_id,
            store_id,
            rider_id,
            city AS city_raw,
            {CITY_CANONICAL_SQL} AS city,
            created_at AS created_at_raw,
            {TIMESTAMP_IST_SQL} AS created_at_ist,
            (created_at LIKE '%Z') AS is_utc_raw,
            source_system,
            status,
            CAST(gmv AS DOUBLE) AS gmv,
            CAST(discount AS DOUBLE) AS discount,
            CAST(delivery_fee AS DOUBLE) AS delivery_fee,
            NULLIF(TRIM(promo_code), '') AS promo_code,
            CAST(promised_minutes AS INTEGER) AS promised_minutes,
            CAST(delivered_minutes AS INTEGER) AS delivered_minutes,
            (is_test = 'True') AS is_test
        FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true);
    """)

    # Fail-fast data contract assertions on canonical city & order status
    bad_cities = con.execute(
        f"SELECT DISTINCT city FROM orders_raw WHERE city NOT IN ({', '.join(repr(c) for c in CANONICAL_CITIES)})"
    ).fetchall()
    if bad_cities:
        raise ValueError(f"Unmapped canonical city values encountered: {[r[0] for r in bad_cities]}")

    bad_statuses = con.execute(
        f"SELECT DISTINCT status FROM orders_raw WHERE status NOT IN ({', '.join(repr(s) for s in ALLOWED_STATUSES)})"
    ).fetchall()
    if bad_statuses:
        raise ValueError(f"Unexpected order status values encountered: {[r[0] for r in bad_statuses]}")

    # Audit metrics before cleaning
    raw_rows = con.execute("SELECT COUNT(*) FROM orders_raw").fetchone()[0]
    utc_raw_rows = con.execute("SELECT COUNT(*) FROM orders_raw WHERE is_utc_raw").fetchone()[0]
    non_canonical_city_rows = con.execute(
        "SELECT COUNT(*) FROM orders_raw WHERE city_raw != city"
    ).fetchone()[0]
    distinct_order_ids_raw = con.execute("SELECT COUNT(DISTINCT order_id) FROM orders_raw").fetchone()[0]
    duplicate_rows_total = raw_rows - distinct_order_ids_raw

    # Deduplicate by order_id (preferring app/IST canonical record if both exist, deterministic tiebreak)
    con.execute("""
        CREATE TABLE orders_dedup AS
        SELECT * EXCLUDE (rn)
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY order_id
                       ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                                CASE WHEN city_raw = city THEN 0 ELSE 1 END,
                                created_at_raw
                   ) AS rn
            FROM orders_raw
        )
        WHERE rn = 1;
    """)

    dedup_rows = con.execute("SELECT COUNT(*) FROM orders_dedup").fetchone()[0]
    test_rows_after_dedup = con.execute("SELECT COUNT(*) FROM orders_dedup WHERE is_test").fetchone()[0]
    test_rows_raw = con.execute("SELECT COUNT(*) FROM orders_raw WHERE is_test").fetchone()[0]

    # Exclude test orders
    con.execute("""
        CREATE TABLE orders_no_test AS
        SELECT * FROM orders_dedup WHERE NOT is_test;
    """)
    no_test_rows = con.execute("SELECT COUNT(*) FROM orders_no_test").fetchone()[0]

    # Status breakdown after dedup + removing test orders
    status_counts = dict(
        con.execute("SELECT status, COUNT(*) FROM orders_no_test GROUP BY 1").fetchall()
    )

    # Separate refunds (-R rows) and link to base order_id
    con.execute("""
        CREATE TABLE refunds_clean AS
        SELECT
            order_id AS refund_order_id,
            REPLACE(order_id, '-R', '') AS order_id,
            customer_id,
            store_id,
            city,
            created_at_ist AS refund_created_at_ist,
            ABS(gmv) AS refunded_gmv,
            gmv AS refund_gmv_signed
        FROM orders_no_test
        WHERE status = 'REFUNDED';
    """)

    # Cleaned delivered orders enriched with refund amount, hour cost, night/day flag, and experiment group
    con.execute(f"""
        CREATE TABLE orders_delivered AS
        SELECT
            o.order_id,
            o.customer_id,
            o.store_id,
            o.rider_id,
            o.city,
            o.created_at_ist,
            CAST(o.created_at_ist AS DATE) AS order_date_ist,
            EXTRACT(HOUR FROM o.created_at_ist)::INTEGER AS hour_ist,
            CASE
                WHEN EXTRACT(HOUR FROM o.created_at_ist) IN (0, 1, 2, 3) THEN 'Night'
                ELSE 'Day'
            END AS period,
            CASE
                WHEN EXTRACT(HOUR FROM o.created_at_ist) IN (0, 1, 2, 3) THEN '00:00-04:00 (Night)'
                WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 6 AND 11 THEN '06:00-12:00 (Morning)'
                WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 12 AND 16 THEN '12:00-17:00 (Afternoon)'
                WHEN EXTRACT(HOUR FROM o.created_at_ist) BETWEEN 17 AND 21 THEN '17:00-22:00 (Evening)'
                ELSE '22:00-24:00 (Late Day)'
            END AS hour_band,
            (o.created_at_ist >= TIMESTAMP '{LAUNCH_TIMESTAMP_IST}') AS is_since_launch,
            (DATE_DIFF('day', DATE '{DATA_START_DATE}', CAST(o.created_at_ist AS DATE)) // 7 + 1)::INTEGER AS week_num,
            o.source_system,
            o.gmv,
            o.discount,
            o.delivery_fee,
            o.promo_code,
            o.promised_minutes,
            o.delivered_minutes,
            (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
            COALESCE(ref.refunded_gmv, 0.0) AS refunded_gmv,
            (ref.refunded_gmv IS NOT NULL) AS is_refunded,
            o.gmv - COALESCE(ref.refunded_gmv, 0.0) AS net_gmv,
            {cost_cfg.gross_margin_on_goods} * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
            cr.rider_cost_per_order AS rider_cost,
            {cost_cfg.packaging_cost_per_order} AS packaging_cost,
            e.experiment_group
        FROM orders_no_test o
        JOIN cost_rider_by_hour cr
          ON EXTRACT(HOUR FROM o.created_at_ist)::INTEGER = cr.hour
        JOIN experiment_assignment e
          ON o.customer_id = e.customer_id
        LEFT JOIN refunds_clean ref
          ON o.order_id = ref.order_id
        WHERE o.status = 'DELIVERED';
    """)

    delivered_rows = con.execute("SELECT COUNT(*) FROM orders_delivered").fetchone()[0]

    # Store-night grid (16 night-enabled stores x 56 nights = 896 store-nights)
    con.execute(f"""
        CREATE TABLE store_nights_post AS
        WITH nights AS (
            SELECT CAST(d AS DATE) AS night_date
            FROM generate_series(DATE '{LAUNCH_START_DATE}', DATE '{DATA_END_DATE}', INTERVAL '1 day') AS t(d)
        ),
        ns AS (
            SELECT store_id, city FROM stores WHERE night_enabled = true
        ),
        ord AS (
            SELECT store_id, order_date_ist AS night_date, COUNT(*) AS night_orders
            FROM orders_delivered
            WHERE is_since_launch AND period = 'Night'
            GROUP BY 1, 2
        )
        SELECT
            ns.store_id,
            ns.city,
            n.night_date,
            (DATE_DIFF('day', DATE '{DATA_START_DATE}', n.night_date) // 7 + 1)::INTEGER AS week_num,
            COALESCE(o.night_orders, 0) AS night_orders,
            {cost_cfg.night_store_cost_per_store_per_night_inr} AS night_store_cost_inr
        FROM ns
        CROSS JOIN nights n
        LEFT JOIN ord o ON ns.store_id = o.store_id AND n.night_date = o.night_date;
    """)

    # Export clean parquet files for fast dashboard & downstream reads
    con.execute(f"COPY orders_delivered TO '{OUT_DATA_DIR / 'orders_delivered.parquet'}' (FORMAT PARQUET);")
    con.execute(f"COPY refunds_clean TO '{OUT_DATA_DIR / 'refunds_clean.parquet'}' (FORMAT PARQUET);")
    con.execute(f"COPY store_nights_post TO '{OUT_DATA_DIR / 'store_nights_post.parquet'}' (FORMAT PARQUET);")
    con.execute(f"COPY experiment_assignment TO '{OUT_DATA_DIR / 'experiment_assignment.parquet'}' (FORMAT PARQUET);")

    # Detailed city-spelling breakdown for M1 audit log
    city_spelling_breakdown = con.execute("""
        SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
        FROM orders_raw
        GROUP BY 1, 2
        ORDER BY raw_rows DESC
    """).fetchall()

    dup_breakdown = con.execute("""
        SELECT status, is_test, COUNT(*) AS raw_rows, COUNT(DISTINCT order_id) AS distinct_ids,
               COUNT(*) - COUNT(DISTINCT order_id) AS dup_rows_removed
        FROM orders_raw
        GROUP BY 1, 2
        ORDER BY 1, 2
    """).fetchall()

    audit = {
        "raw_rows": raw_rows,
        "utc_raw_rows": utc_raw_rows,
        "ist_raw_rows": raw_rows - utc_raw_rows,
        "non_canonical_city_raw_rows": non_canonical_city_rows,
        "duplicate_rows_removed_total": duplicate_rows_total,
        "rows_after_dedup": dedup_rows,
        "test_rows_raw": test_rows_raw,
        "test_rows_removed_after_dedup": test_rows_after_dedup,
        "rows_after_dedup_and_no_test": no_test_rows,
        "status_counts_after_dedup_no_test": status_counts,
        "delivered_orders_clean_all_16_weeks": delivered_rows,
        "cancelled_rows_excluded": status_counts.get("CANCELLED", 0),
        "refund_rows_linked_via_order_id": status_counts.get("REFUNDED", 0),
        "city_spellings": [
            {"raw": r[0], "clean": r[1], "raw_rows": r[2]} for r in city_spelling_breakdown
        ],
        "duplicate_breakdown": [
            {"status": r[0], "is_test": r[1], "raw_rows": r[2], "distinct_ids": r[3], "dup_removed": r[4]}
            for r in dup_breakdown
        ],
    }

    (OUT_DIR / "cleaning_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    con.close()
    logger.info("Cleaned %s raw rows -> %s delivered orders.", f"{raw_rows:,}", f"{delivered_rows:,}")
    return audit


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(json.dumps(build_clean_dataset(), indent=2))
