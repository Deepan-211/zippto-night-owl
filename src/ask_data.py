"""Deterministic Natural-Language-to-DuckDB-SQL engine for the 'Ask the Data' bonus tab."""
from __future__ import annotations

import re
import duckdb
import pandas as pd


def answer_question(con: duckdb.DuckDBPyConnection, question: str) -> dict:
    """Translate a natural-language business question into a live DuckDB query and concise answer."""
    q = question.lower().strip()
    if not q:
        return {
            "summary": "Ask a question about orders, GMV, margin, on-time %, repeat rate, refunds, cities, hours, or experiment lift.",
            "sql": "",
            "df": pd.DataFrame(),
        }

    # Detect scope filters
    cities = [c for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"] if c.lower() in q or (c == "Bengaluru" and "bangalore" in q)]
    if "pre-launch" in q or "before launch" in q:
        scope_cond = "NOT is_since_launch"
        scope_label = "Pre-launch (Weeks 1-8)"
    elif "all 16" in q or "16 week" in q or "all weeks" in q:
        scope_cond = "TRUE"
        scope_label = "All 16 weeks"
    else:
        scope_cond = "is_since_launch"
        scope_label = "Since launch (Weeks 9-16)"

    period_cond = ""
    period_label = "All hours"
    if "night" in q and "day" not in q:
        period_cond = " AND period = 'Night'"
        period_label = "Night (00:00-04:00 IST)"
    elif "day" in q and "night" not in q:
        period_cond = " AND period = 'Day'"
        period_label = "Day (06:00-24:00 IST)"

    city_cond = ""
    if cities:
        c_list = ", ".join(f"'{c}'" for c in cities)
        city_cond = f" AND city IN ({c_list})"

    where_sql = f"{scope_cond}{period_cond}{city_cond}"

    # Detect grouping
    group_cols = []
    if "by city" in q or "each city" in q or "which city" in q or "cities" in q:
        group_cols.append("city")
    if "by hour" in q or "hourly" in q or "hour band" in q:
        group_cols.append("hour_ist" if "hourly" in q or "each hour" in q else "hour_band")
    if "by week" in q or "weekly" in q or "trend" in q or "over time" in q:
        group_cols.append("week_num")
    if ("night" in q and "day" in q) or "by period" in q:
        group_cols.append("period")
    if "experiment" in q or "free delivery" in q or "control" in q or "lift" in q or "ab test" in q:
        if "experiment_group" not in group_cols:
            group_cols.append("experiment_group")

    # Special intent: repeat rate
    if "repeat" in q:
        grp_select = ", ".join(group_cols) + (", " if group_cols else "")
        grp_by = ", ".join(group_cols) + (", " if group_cols else "")
        outer_grp = ", ".join(group_cols)
        sql = f"""
WITH cust_orders AS (
    SELECT {grp_select}customer_id, COUNT(*) AS order_cnt
    FROM orders_delivered
    WHERE {where_sql}
    GROUP BY {grp_by}customer_id
)
SELECT {grp_select}
       COUNT(*) AS customers,
       COUNT(*) FILTER (WHERE order_cnt >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_cnt >= 2) / COUNT(*), 2) AS repeat_rate_pct
FROM cust_orders
{('GROUP BY ' + outer_grp) if outer_grp else ''}
{('ORDER BY ' + outer_grp) if outer_grp else ''};
""".strip()
        df = con.execute(sql).df()
        return {
            "summary": f"Repeat rate ({scope_label}, {period_label}) across {int(df['customers'].sum()):,} customers.",
            "sql": sql,
            "df": df,
        }

    # Special intent: experiment lift per assigned user
    if "lift" in q or "per user" in q or "per assigned" in q:
        sql = f"""
WITH u AS (
    SELECT
        e.experiment_group,
        e.customer_id,
        COUNT(o.order_id) AS orders,
        COALESCE(SUM(o.gmv), 0.0) AS gmv,
        COALESCE(SUM(o.net_revenue - o.rider_cost - o.packaging_cost), 0.0) AS var_cm
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
      ON e.customer_id = o.customer_id
     AND {where_sql.replace('city', 'o.city').replace('period', 'o.period').replace('is_since_launch', 'o.is_since_launch')}
    GROUP BY 1, 2
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(orders) AS total_orders,
    ROUND(AVG(orders), 4) AS orders_per_user,
    ROUND(AVG(gmv), 2) AS gmv_per_user,
    ROUND(AVG(var_cm), 2) AS var_cm_per_user_inr
FROM u
GROUP BY 1
ORDER BY 1;
""".strip()
        df = con.execute(sql).df()
        c_val = df.loc[df["experiment_group"] == "control", "orders_per_user"].iloc[0]
        f_val = df.loc[df["experiment_group"] == "free_delivery", "orders_per_user"].iloc[0]
        lift = (f_val / c_val - 1.0) * 100.0 if c_val else 0.0
        return {
            "summary": f"Experiment ITT ({scope_label}, {period_label}): Free delivery = {f_val:.4f} orders/user vs Control = {c_val:.4f} ({lift:+.2f}% lift).",
            "sql": sql,
            "df": df,
        }

    # Default multi-metric aggregation (handles margin, GMV, AOV, on-time, refunds, orders)
    if not group_cols and ("city" in q or "worst" in q or "best" in q or "most" in q):
        group_cols = ["city"]

    grp_select = (", ".join(group_cols) + ",\n    ") if group_cols else ""
    grp_by = f"GROUP BY {', '.join(group_cols)}" if group_cols else ""

    # Include store cost when querying Night or period breakdown post-launch
    include_store = ("margin" in q or "profit" in q or "burn" in q or "loss" in q or "store cost" in q)
    if include_store and "city" in group_cols and "period" not in group_cols and period_cond == " AND period = 'Night'":
        sql = f"""
WITH ord AS (
    SELECT city, COUNT(*) AS orders, SUM(gmv) AS gross_gmv, SUM(net_gmv) AS net_gmv,
           SUM(net_revenue) AS net_rev, SUM(rider_cost) AS rider_cost, SUM(packaging_cost) AS pkg_cost
    FROM orders_delivered
    WHERE {where_sql}
    GROUP BY city
),
sc AS (
    SELECT city, SUM(night_store_cost_inr) AS store_cost
    FROM store_nights_post
    GROUP BY city
)
SELECT
    o.city,
    o.orders,
    ROUND(o.net_gmv, 2) AS net_gmv_inr,
    ROUND(o.gross_gmv / o.orders, 2) AS aov_inr,
    ROUND(s.store_cost / o.orders, 2) AS store_cost_per_order,
    ROUND((o.net_rev - o.rider_cost - o.pkg_cost - s.store_cost) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.net_rev - o.rider_cost - o.pkg_cost - s.store_cost, 2) AS total_contribution_margin_inr
FROM ord o
JOIN sc s ON o.city = s.city
ORDER BY contribution_margin_per_order ASC;
""".strip()
        df = con.execute(sql).df()
        return {
            "summary": f"Night unit economics by city ({scope_label}), including ₹2,300/night fixed store costs.",
            "sql": sql,
            "df": df,
        }

    order_by = ""
    if "gmv" in q:
        order_by = "ORDER BY net_gmv_inr DESC"
    elif "margin" in q or "profit" in q:
        order_by = "ORDER BY var_cm_per_order_inr DESC"
    elif "on-time" in q or "ontime" in q or "sla" in q:
        order_by = "ORDER BY on_time_pct DESC"
    elif "refund" in q:
        order_by = "ORDER BY refund_rate_pct DESC"
    elif group_cols:
        order_by = f"ORDER BY {group_cols[0]}"

    sql = f"""
SELECT
    {grp_select}COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_inr,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refunded_gmv) / NULLIF(SUM(gmv), 0.0), 2) AS refund_rate_pct,
    ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order_inr
FROM orders_delivered
WHERE {where_sql}
{grp_by}
{order_by};
""".strip()
    df = con.execute(sql).df()
    tot_orders = int(df["orders"].sum())
    tot_net_gmv = float(df["net_gmv_inr"].sum())
    return {
        "summary": f"Returned {len(df)} row(s) covering {tot_orders:,} delivered orders and ₹{tot_net_gmv:,.2f} Net GMV ({scope_label}, {period_label}). Note: var_cm excludes fixed night store overhead unless grouped by city at night.",
        "sql": sql,
        "df": df,
    }
