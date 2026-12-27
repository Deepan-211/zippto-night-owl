"""Inspect duplicate differences, test-order duplicates, and refund-to-order linkage."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

print("=== 1. SAMPLE NON-EXACT DUPLICATES ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    dup_ids AS (
        SELECT order_id
        FROM raw
        GROUP BY order_id
        HAVING COUNT(*) > 1
           AND COUNT(DISTINCT (customer_id, store_id, rider_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test)) > 1
        LIMIT 8
    )
    SELECT r.* FROM raw r JOIN dup_ids d ON r.order_id = d.order_id
    ORDER BY r.order_id, r.source_system
""").df().to_string())

print("\n=== 2. WHICH COLUMNS DIFFER IN NON-EXACT DUPLICATES? ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    grp AS (
        SELECT order_id,
            COUNT(*) AS cnt,
            COUNT(DISTINCT customer_id) AS d_cust,
            COUNT(DISTINCT store_id) AS d_store,
            COUNT(DISTINCT rider_id) AS d_rider,
            COUNT(DISTINCT city) AS d_city,
            COUNT(DISTINCT created_at) AS d_ts,
            COUNT(DISTINCT source_system) AS d_src,
            COUNT(DISTINCT status) AS d_status,
            COUNT(DISTINCT gmv) AS d_gmv,
            COUNT(DISTINCT discount) AS d_disc,
            COUNT(DISTINCT delivery_fee) AS d_fee,
            COUNT(DISTINCT is_test) AS d_test
        FROM raw GROUP BY order_id HAVING cnt > 1
    )
    SELECT
        COUNT(*) AS total_dup_order_ids,
        SUM(cnt - 1) AS total_extra_rows,
        SUM(CASE WHEN d_cust > 1 THEN 1 ELSE 0 END) AS diff_cust,
        SUM(CASE WHEN d_store > 1 THEN 1 ELSE 0 END) AS diff_store,
        SUM(CASE WHEN d_rider > 1 THEN 1 ELSE 0 END) AS diff_rider,
        SUM(CASE WHEN d_city > 1 THEN 1 ELSE 0 END) AS diff_city,
        SUM(CASE WHEN d_ts > 1 THEN 1 ELSE 0 END) AS diff_ts,
        SUM(CASE WHEN d_src > 1 THEN 1 ELSE 0 END) AS diff_src,
        SUM(CASE WHEN d_status > 1 THEN 1 ELSE 0 END) AS diff_status,
        SUM(CASE WHEN d_gmv > 1 THEN 1 ELSE 0 END) AS diff_gmv,
        SUM(CASE WHEN d_disc > 1 THEN 1 ELSE 0 END) AS diff_disc,
        SUM(CASE WHEN d_fee > 1 THEN 1 ELSE 0 END) AS diff_fee,
        SUM(CASE WHEN d_test > 1 THEN 1 ELSE 0 END) AS diff_test
    FROM grp
""").df().to_string())

print("\n=== 3. DUPLICATES BREAKDOWN BY STATUS AND IS_TEST ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true))
    SELECT status, is_test, COUNT(*) AS raw_rows, COUNT(DISTINCT order_id) AS distinct_ids, COUNT(*) - COUNT(DISTINCT order_id) AS dup_rows
    FROM raw GROUP BY 1, 2 ORDER BY 1, 2
""").df().to_string())

print("\n=== 4. REFUNDED (-R) LINKAGE TO ORIGINAL DELIVERED ORDER ===")
print(con.execute(f"""
    WITH raw AS (
        SELECT *,
            CASE
                WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
                ELSE CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    ),
    ref AS (SELECT DISTINCT REPLACE(order_id, '-R', '') AS base_id, * EXCLUDE (order_id) FROM raw WHERE status = 'REFUNDED'),
    orig AS (SELECT DISTINCT order_id, * EXCLUDE (order_id) FROM raw WHERE status != 'REFUNDED')
    SELECT
        (SELECT COUNT(*) FROM ref) AS distinct_refunds,
        COUNT(*) AS matched_to_orig,
        SUM(CASE WHEN orig.status = 'DELIVERED' THEN 1 ELSE 0 END) AS orig_delivered,
        SUM(CASE WHEN orig.status = 'CANCELLED' THEN 1 ELSE 0 END) AS orig_cancelled,
        SUM(CASE WHEN ABS(CAST(ref.gmv AS DOUBLE)) = CAST(orig.gmv AS DOUBLE) THEN 1 ELSE 0 END) AS full_gmv_refund,
        SUM(CASE WHEN ABS(CAST(ref.gmv AS DOUBLE)) < CAST(orig.gmv AS DOUBLE) THEN 1 ELSE 0 END) AS partial_gmv_refund,
        SUM(CASE WHEN EXTRACT(HOUR FROM orig.created_at_ist) IN (0,1,2,3) THEN 1 ELSE 0 END) AS orig_is_night,
        SUM(CASE WHEN EXTRACT(HOUR FROM ref.created_at_ist) IN (0,1,2,3) THEN 1 ELSE 0 END) AS ref_ts_is_night,
        SUM(CASE WHEN (EXTRACT(HOUR FROM orig.created_at_ist) IN (0,1,2,3)) != (EXTRACT(HOUR FROM ref.created_at_ist) IN (0,1,2,3)) THEN 1 ELSE 0 END) AS night_day_mismatch,
        SUM(CASE WHEN orig.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' AND ref.created_at_ist < TIMESTAMP '2026-09-28 00:00:00' THEN 1 ELSE 0 END) AS launch_mismatch1,
        SUM(CASE WHEN orig.created_at_ist < TIMESTAMP '2026-09-28 00:00:00' AND ref.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN 1 ELSE 0 END) AS launch_mismatch2
    FROM ref
    LEFT JOIN orig ON ref.base_id = orig.order_id
""").df().to_string())

print("\n=== 5. SAMPLE REFUND vs ORIGINAL PAIRS ===")
print(con.execute(f"""
    WITH raw AS (
        SELECT *,
            CASE
                WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
                ELSE CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    ),
    ref AS (SELECT DISTINCT order_id AS ref_id, REPLACE(order_id, '-R', '') AS base_id, created_at_ist AS ref_ist, gmv AS ref_gmv FROM raw WHERE status = 'REFUNDED'),
    orig AS (SELECT DISTINCT order_id, status, created_at_ist AS orig_ist, gmv AS orig_gmv, discount, delivery_fee FROM raw WHERE status != 'REFUNDED')
    SELECT ref.ref_id, orig.order_id, orig.status, orig.orig_ist, ref.ref_ist, orig.orig_gmv, ref.ref_gmv
    FROM ref JOIN orig ON ref.base_id = orig.order_id
    WHERE (EXTRACT(HOUR FROM orig.orig_ist) IN (0,1,2,3)) != (EXTRACT(HOUR FROM ref.ref_ist) IN (0,1,2,3))
    LIMIT 10
""").df().to_string())
