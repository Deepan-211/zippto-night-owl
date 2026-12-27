"""Shared DuckDB query engine for the Zippto Night Owl Streamlit dashboard."""
from __future__ import annotations

import duckdb
import pandas as pd

from src.config import (
    ALLOWED_EXPERIMENT_GROUPS,
    ALLOWED_HOUR_BANDS,
    CANONICAL_CITIES,
    DATA_DIR,
    DATASET_DIR,
)

ORDERS_PARQUET = DATA_DIR / "orders_delivered.parquet"
STORE_NIGHTS_PARQUET = DATA_DIR / "store_nights_post.parquet"
EXP_PARQUET = DATA_DIR / "experiment_assignment.parquet"
STORES_CSV = DATASET_DIR / "stores.csv"
EXP_CSV = DATASET_DIR / "experiment_assignment.csv"


def get_connection() -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection with Parquet tables materialized once at startup."""
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE TABLE orders_delivered AS SELECT * FROM read_parquet('{ORDERS_PARQUET.as_posix()}');")
    con.execute(f"CREATE TABLE store_nights_post AS SELECT * FROM read_parquet('{STORE_NIGHTS_PARQUET.as_posix()}');")
    if STORES_CSV.exists():
        con.execute(f"CREATE TABLE stores AS SELECT * FROM read_csv_auto('{STORES_CSV.as_posix()}');")
    if EXP_PARQUET.exists():
        con.execute(f"CREATE TABLE experiment_assignment AS SELECT * FROM read_parquet('{EXP_PARQUET.as_posix()}');")
    elif EXP_CSV.exists():
        con.execute(f"CREATE TABLE experiment_assignment AS SELECT * FROM read_csv_auto('{EXP_CSV.as_posix()}');")
    return con


def _validate_filters(
    cities: list[str],
    hour_bands: list[str],
    weeks: list[int],
    exp_groups: list[str],
) -> None:
    """Enforce strict allow-list validation before building SQL predicates."""
    if not set(cities).issubset(CANONICAL_CITIES):
        raise ValueError(f"Invalid city filter(s): {set(cities) - set(CANONICAL_CITIES)}")
    if not set(hour_bands).issubset(ALLOWED_HOUR_BANDS):
        raise ValueError(f"Invalid hour band filter(s): {set(hour_bands) - set(ALLOWED_HOUR_BANDS)}")
    if not all(isinstance(w, int) and 1 <= w <= 16 for w in weeks):
        raise ValueError(f"Invalid week filter(s): {weeks}")
    if not set(exp_groups).issubset(ALLOWED_EXPERIMENT_GROUPS):
        raise ValueError(f"Invalid experiment group filter(s): {set(exp_groups) - set(ALLOWED_EXPERIMENT_GROUPS)}")


def _in_clause(values: list[str] | list[int], is_str: bool = True) -> str:
    if is_str:
        escaped = [f"'{str(v).replace(chr(39), chr(39)*2)}'" for v in values]
        return "(" + ", ".join(escaped) + ")"
    return "(" + ", ".join(str(int(v)) for v in values) + ")"


def query_filtered_summary(
    con: duckdb.DuckDBPyConnection,
    cities: list[str],
    hour_bands: list[str],
    weeks: list[int],
    exp_groups: list[str],
) -> dict:
    """Compute filtered KPIs, weekly trends, city/hour breakdown, and store drill-down."""
    if not (cities and hour_bands and weeks and exp_groups):
        return {"empty": True}

    _validate_filters(cities, hour_bands, weeks, exp_groups)

    c_in = _in_clause(cities, True)
    h_in = _in_clause(hour_bands, True)
    w_in = _in_clause(weeks, False)
    e_in = _in_clause(exp_groups, True)

    night_selected = "00:00-04:00 (Night)" in hour_bands
    post_weeks = [w for w in weeks if w >= 9]

    # Materialize the filtered slice once so downstream aggregations avoid rescanning 317k rows
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _filtered_slice AS
        SELECT *
        FROM orders_delivered
        WHERE city IN {c_in}
          AND hour_band IN {h_in}
          AND week_num IN {w_in}
          AND experiment_group IN {e_in};
    """)

    try:
        store_cost_total = 0.0
        if night_selected and post_weeks:
            pw_in = _in_clause(post_weeks, False)
            share_row = con.execute(f"""
                SELECT
                    COALESCE(SUM(CASE WHEN experiment_group IN {e_in} THEN 1 ELSE 0 END) * 1.0 / NULLIF(COUNT(*), 0), 0.0)
                FROM orders_delivered
                WHERE period = 'Night' AND city IN {c_in} AND week_num IN {pw_in}
            """).fetchone()
            exp_share = float(share_row[0] or 0.0)
            raw_store_cost = con.execute(f"""
                SELECT COALESCE(SUM(night_store_cost_inr), 0.0)
                FROM store_nights_post
                WHERE city IN {c_in} AND week_num IN {pw_in}
            """).fetchone()[0]
            store_cost_total = float(raw_store_cost) * exp_share

        kpi_row = con.execute("""
            WITH cust AS (SELECT customer_id, COUNT(*) AS cnt FROM _filtered_slice GROUP BY 1)
            SELECT
                COUNT(*) AS orders,
                COALESCE(SUM(gmv), 0.0) AS gross_gmv,
                COALESCE(SUM(net_gmv), 0.0) AS net_gmv,
                COALESCE(AVG(gmv), 0.0) AS aov,
                COALESCE(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 0.0) AS on_time_pct,
                COALESCE(100.0 * SUM(refunded_gmv) / NULLIF(SUM(gmv), 0.0), 0.0) AS refund_rate_pct,
                COALESCE(SUM(net_revenue), 0.0) AS total_net_revenue,
                COALESCE(SUM(rider_cost), 0.0) AS total_rider_cost,
                COALESCE(SUM(packaging_cost), 0.0) AS total_packaging_cost,
                COALESCE((SELECT 100.0 * COUNT(*) FILTER (WHERE cnt >= 2) / NULLIF(COUNT(*), 0) FROM cust), 0.0) AS repeat_rate_pct,
                (SELECT COUNT(*) FROM cust) AS active_customers
            FROM _filtered_slice
        """).fetchone()

        orders = int(kpi_row[0])
        if orders == 0:
            return {"empty": True}

        net_rev = float(kpi_row[6])
        rider_cost = float(kpi_row[7])
        pkg_cost = float(kpi_row[8])
        total_cm = net_rev - rider_cost - pkg_cost - store_cost_total

        kpis = {
            "orders": orders,
            "gross_gmv": float(kpi_row[1]),
            "net_gmv": float(kpi_row[2]),
            "aov": float(kpi_row[3]),
            "on_time_pct": float(kpi_row[4]),
            "refund_rate_pct": float(kpi_row[5]),
            "net_revenue": net_rev,
            "rider_cost": rider_cost,
            "packaging_cost": pkg_cost,
            "store_cost": store_cost_total,
            "total_cm": total_cm,
            "cm_per_order": total_cm / orders,
            "repeat_rate_pct": float(kpi_row[9]),
            "active_customers": int(kpi_row[10]),
        }

        weekly_df = con.execute("""
            SELECT
                week_num,
                period,
                COUNT(*) AS orders,
                ROUND(SUM(net_gmv), 2) AS net_gmv,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
            FROM _filtered_slice
            GROUP BY 1, 2
            ORDER BY 1, 2
        """).df()

        pw_clause = _in_clause(post_weeks, False) if post_weeks else "(-1)"
        night_flag = 1 if (night_selected and post_weeks) else 0
        city_period_df = con.execute(f"""
            WITH tot_city_night AS (
                SELECT city, COUNT(*) AS all_night_orders
                FROM orders_delivered
                WHERE period = 'Night' AND is_since_launch AND city IN {c_in}
                  AND week_num IN {pw_clause}
                GROUP BY 1
            ),
            sc AS (
                SELECT city, SUM(night_store_cost_inr) AS raw_store_cost
                FROM store_nights_post
                WHERE city IN {c_in} AND week_num IN {pw_clause}
                GROUP BY 1
            ),
            agg AS (
                SELECT
                    city,
                    period,
                    COUNT(*) AS orders,
                    SUM(gmv) AS gross_gmv,
                    SUM(net_gmv) AS net_gmv,
                    AVG(gmv) AS aov,
                    100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
                    100.0 * SUM(refunded_gmv) / NULLIF(SUM(gmv), 0.0) AS refund_rate_pct,
                    SUM(net_revenue) AS net_rev,
                    SUM(rider_cost) AS rider_cost,
                    SUM(packaging_cost) AS pkg_cost
                FROM _filtered_slice
                GROUP BY 1, 2
            )
            SELECT
                a.city,
                a.period,
                a.orders,
                ROUND(a.net_gmv, 2) AS net_gmv,
                ROUND(a.aov, 2) AS aov,
                ROUND(a.on_time_pct, 2) AS on_time_pct,
                ROUND(a.refund_rate_pct, 2) AS refund_rate_pct,
                ROUND(
                    CASE
                        WHEN a.period = 'Night' AND {night_flag} = 1
                        THEN COALESCE(sc.raw_store_cost * (a.orders * 1.0 / NULLIF(t.all_night_orders, 0)), 0.0)
                        ELSE 0.0
                    END, 2
                ) AS allocated_store_cost,
                ROUND(
                    (a.net_rev - a.rider_cost - a.pkg_cost -
                     CASE
                         WHEN a.period = 'Night' AND {night_flag} = 1
                         THEN COALESCE(sc.raw_store_cost * (a.orders * 1.0 / NULLIF(t.all_night_orders, 0)), 0.0)
                         ELSE 0.0
                     END) / a.orders, 2
                ) AS cm_per_order
            FROM agg a
            LEFT JOIN tot_city_night t ON a.city = t.city
            LEFT JOIN sc ON a.city = sc.city
            ORDER BY a.period DESC, cm_per_order DESC
        """).df()

        hour_df = con.execute("""
            SELECT
                hour_ist,
                hour_band,
                period,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS aov,
                ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
            FROM _filtered_slice
            GROUP BY 1, 2, 3
            ORDER BY 1
        """).df()

        store_df = con.execute("""
            WITH cust AS (SELECT store_id, customer_id, COUNT(*) AS cnt FROM _filtered_slice GROUP BY 1, 2),
            rep AS (
                SELECT store_id,
                       ROUND(100.0 * COUNT(*) FILTER (WHERE cnt >= 2) / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct
                FROM cust GROUP BY 1
            )
            SELECT
                f.store_id,
                f.city,
                COUNT(*) AS orders,
                ROUND(SUM(f.net_gmv), 2) AS net_gmv,
                ROUND(AVG(f.gmv), 2) AS aov,
                ROUND(100.0 * AVG(CASE WHEN f.is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                COALESCE(r.repeat_rate_pct, 0.0) AS repeat_rate_pct,
                ROUND(AVG(f.net_revenue - f.rider_cost - f.packaging_cost), 2) AS var_cm_per_order
            FROM _filtered_slice f
            LEFT JOIN rep r ON f.store_id = r.store_id
            GROUP BY 1, 2, r.repeat_rate_pct
            ORDER BY f.city, orders DESC
        """).df()

        return {
            "empty": False,
            "kpis": kpis,
            "weekly_df": weekly_df,
            "city_period_df": city_period_df,
            "hour_df": hour_df,
            "store_df": store_df,
        }
    finally:
        con.execute("DROP TABLE IF EXISTS _filtered_slice;")
