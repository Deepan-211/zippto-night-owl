"""Shared DuckDB query engine for the Zippto Night Owl Streamlit dashboard."""
from __future__ import annotations

from pathlib import Path
import duckdb
import pandas as pd

ORDERS_PARQUET = Path("data/orders_delivered.parquet")
STORE_NIGHTS_PARQUET = Path("data/store_nights_post.parquet")
EXP_PARQUET = Path("data/experiment_assignment.parquet")
STORES_CSV = Path("dataset/stores.csv")
EXP_CSV = Path("dataset/experiment_assignment.csv")


def get_connection() -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection with views over clean Parquet files."""
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE VIEW orders_delivered AS SELECT * FROM read_parquet('{ORDERS_PARQUET.as_posix()}');")
    con.execute(f"CREATE VIEW store_nights_post AS SELECT * FROM read_parquet('{STORE_NIGHTS_PARQUET.as_posix()}');")
    if STORES_CSV.exists():
        con.execute(f"CREATE VIEW stores AS SELECT * FROM read_csv_auto('{STORES_CSV.as_posix()}');")
    if EXP_PARQUET.exists():
        con.execute(f"CREATE VIEW experiment_assignment AS SELECT * FROM read_parquet('{EXP_PARQUET.as_posix()}');")
    elif EXP_CSV.exists():
        con.execute(f"CREATE VIEW experiment_assignment AS SELECT * FROM read_csv_auto('{EXP_CSV.as_posix()}');")
    return con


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

    c_in = _in_clause(cities, True)
    h_in = _in_clause(hour_bands, True)
    w_in = _in_clause(weeks, False)
    e_in = _in_clause(exp_groups, True)

    where_sql = f"""
        city IN {c_in}
        AND hour_band IN {h_in}
        AND week_num IN {w_in}
        AND experiment_group IN {e_in}
    """

    # Calculate night store cost allocation when Night hour band and post-launch weeks (>=9) are selected
    night_selected = "00:00-04:00 (Night)" in hour_bands
    post_weeks = [w for w in weeks if w >= 9]

    store_cost_total = 0.0
    if night_selected and post_weeks:
        pw_in = _in_clause(post_weeks, False)
        # Share of night orders represented by selected experiment group(s) so filtering 1 arm scales shared store fixed cost fairly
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

    kpi_row = con.execute(f"""
        WITH f AS (SELECT * FROM orders_delivered WHERE {where_sql}),
        cust AS (SELECT customer_id, COUNT(*) AS cnt FROM f GROUP BY 1)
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
        FROM f
    """).fetchone()

    orders = int(kpi_row[0])
    if orders == 0:
        return {"empty": True}

    net_rev = float(kpi_row[6])
    rider_cost = float(kpi_row[7])
    pkg_cost = float(kpi_row[8])
    total_cm = net_rev - rider_cost - pkg_cost - store_cost_total
    cm_per_order = total_cm / orders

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
        "cm_per_order": cm_per_order,
        "repeat_rate_pct": float(kpi_row[9]),
        "active_customers": int(kpi_row[10]),
    }

    weekly_df = con.execute(f"""
        SELECT
            week_num,
            period,
            COUNT(*) AS orders,
            ROUND(SUM(net_gmv), 2) AS net_gmv,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
        FROM orders_delivered
        WHERE {where_sql}
        GROUP BY 1, 2
        ORDER BY 1, 2
    """).df()

    # City & Period breakdown with proper store cost allocation
    city_period_df = con.execute(f"""
        WITH f AS (SELECT * FROM orders_delivered WHERE {where_sql}),
        tot_city_night AS (
            SELECT city, COUNT(*) AS all_night_orders
            FROM orders_delivered
            WHERE period = 'Night' AND is_since_launch AND city IN {c_in}
              AND week_num IN { _in_clause(post_weeks, False) if post_weeks else '(-1)' }
            GROUP BY 1
        ),
        sc AS (
            SELECT city, SUM(night_store_cost_inr) AS raw_store_cost
            FROM store_nights_post
            WHERE city IN {c_in} AND week_num IN { _in_clause(post_weeks, False) if post_weeks else '(-1)' }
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
            FROM f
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
                    WHEN a.period = 'Night' AND {1 if (night_selected and post_weeks) else 0} = 1
                    THEN COALESCE(sc.raw_store_cost * (a.orders * 1.0 / NULLIF(t.all_night_orders, 0)), 0.0)
                    ELSE 0.0
                END, 2
            ) AS allocated_store_cost,
            ROUND(
                (a.net_rev - a.rider_cost - a.pkg_cost -
                 CASE
                     WHEN a.period = 'Night' AND {1 if (night_selected and post_weeks) else 0} = 1
                     THEN COALESCE(sc.raw_store_cost * (a.orders * 1.0 / NULLIF(t.all_night_orders, 0)), 0.0)
                     ELSE 0.0
                 END) / a.orders, 2
            ) AS cm_per_order
        FROM agg a
        LEFT JOIN tot_city_night t ON a.city = t.city
        LEFT JOIN sc ON a.city = sc.city
        ORDER BY a.period DESC, cm_per_order DESC
    """).df()

    hour_df = con.execute(f"""
        SELECT
            hour_ist,
            hour_band,
            period,
            COUNT(*) AS orders,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
        FROM orders_delivered
        WHERE {where_sql}
        GROUP BY 1, 2, 3
        ORDER BY 1
    """).df()

    store_df = con.execute(f"""
        WITH f AS (SELECT * FROM orders_delivered WHERE {where_sql}),
        cust AS (SELECT store_id, customer_id, COUNT(*) AS cnt FROM f GROUP BY 1, 2),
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
        FROM f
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
