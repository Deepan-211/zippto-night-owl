"""Deterministic Natural-Language-to-DuckDB-SQL engine for the 'Ask the Data' bonus tab."""
from __future__ import annotations

import re
import duckdb
import pandas as pd


def answer_question(con: duckdb.DuckDBPyConnection, question: str) -> dict:
    """Translate a natural-language business question into a live DuckDB query with safe error handling."""
    try:
        return _answer_question_impl(con, question)
    except duckdb.Error as exc:
        return {
            "summary": f"Could not execute query for that phrasing ({exc}). Try asking by city, store, promo code, week, or day/night.",
            "sql": "",
            "df": pd.DataFrame(),
        }


def _answer_question_impl(con: duckdb.DuckDBPyConnection, question: str) -> dict:
    q = question.lower().strip()
    if not q:
        return {
            "summary": "Ask a question about orders, GMV, margin, on-time %, repeat rate, refunds, stores, promo codes, weeks, cities, hours, or experiment lift.",
            "sql": "",
            "df": pd.DataFrame(),
        }

    # Detect scope filters (specific weeks, pre-launch, all 16 weeks, or since launch)
    week_match = re.findall(r"\b(?:week|wk)\s*(\d{1,2})\b", q)
    promo_filters = [p for p in ["NIGHT15", "SAVE15"] if p.lower() in q]
    store_filters = [s.upper() for s in re.findall(r"\bs(?:ben|mum|gur|hyd)\d{2}\b", q)]
    cities = [
        c for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
        if c.lower() in q or (c == "Bengaluru" and ("bangalore" in q or "blr" in q))
    ]

    if week_match:
        wks = sorted({int(w) for w in week_match if 1 <= int(w) <= 16})
        scope_cond = f"week_num IN ({', '.join(str(w) for w in wks)})" if wks else "is_since_launch"
        scope_label = f"Week(s) {', '.join(str(w) for w in wks)}" if wks else "Since launch (Weeks 9-16)"
    elif "pre-launch" in q or "before launch" in q:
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
    if "night" in q and "day" not in q and "night15" not in q:
        period_cond = " AND period = 'Night'"
        period_label = "Night (00:00-04:00 IST)"
    elif "night" in q and "day" not in q and ("orders" in q or "margin" in q or "store" in q or "city" in q):
        # e.g. "night orders with night15"
        if "at night" in q or "night order" in q or "night margin" in q or "night repeat" in q:
            period_cond = " AND period = 'Night'"
            period_label = "Night (00:00-04:00 IST)"
    elif "day" in q and "night" not in q:
        period_cond = " AND period = 'Day'"
        period_label = "Day (06:00-24:00 IST)"

    city_cond = f" AND city IN ({', '.join(repr(c) for c in cities)})" if cities else ""
    store_cond = f" AND store_id IN ({', '.join(repr(s) for s in store_filters)})" if store_filters else ""
    promo_cond = f" AND promo_code IN ({', '.join(repr(p) for p in promo_filters)})" if promo_filters else ""

    where_sql = f"{scope_cond}{period_cond}{city_cond}{store_cond}{promo_cond}"

    # Detect grouping
    group_cols: list[str] = []
    if "by store" in q or "each store" in q or "which store" in q or "stores" in q or "worst store" in q or "best store" in q:
        group_cols.extend(["store_id", "city"])
    if ("by city" in q or "each city" in q or "which city" in q or "cities" in q) and "city" not in group_cols:
        group_cols.append("city")
    if "by hour" in q or "hourly" in q or "hour band" in q:
        group_cols.append("hour_ist" if ("hourly" in q or "each hour" in q) else "hour_band")
    if "by week" in q or "weekly" in q or "trend" in q or "over time" in q:
        group_cols.append("week_num")
    if ("night" in q and "day" in q) or "by period" in q:
        group_cols.append("period")
    if "promo" in q or "discount" in q or ("night15" in q and "save15" in q):
        group_cols.append("COALESCE(promo_code, 'NONE') AS promo_code" if False else "promo_code")
    if "experiment" in q or "free delivery" in q or "control" in q or "lift" in q or "ab test" in q:
        if "experiment_group" not in group_cols:
            group_cols.append("experiment_group")

    # Special intent: repeat rate
    if "repeat" in q:
        sel_cols = ["COALESCE(promo_code, 'NONE') AS promo_code" if c == "promo_code" else c for c in group_cols]
        grp_raw = ", ".join(group_cols) + (", " if group_cols else "")
        grp_sel = ", ".join(sel_cols) + (", " if sel_cols else "")
        outer_grp = ", ".join(group_cols)
        sql = f"""
WITH cust_orders AS (
    SELECT {grp_raw}customer_id, COUNT(*) AS order_cnt
    FROM orders_delivered
    WHERE {where_sql}
    GROUP BY {grp_raw}customer_id
)
SELECT {grp_sel}
       COUNT(*) AS customers,
       COUNT(*) FILTER (WHERE order_cnt >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE order_cnt >= 2) / COUNT(*), 2) AS repeat_rate_pct
FROM cust_orders
{('GROUP BY ' + outer_grp) if outer_grp else ''}
{('ORDER BY repeat_rate_pct DESC' if outer_grp else '')};
""".strip()
        df = con.execute(sql).df()
        return {
            "summary": f"Repeat rate ({scope_label}, {period_label}) across {int(df['customers'].sum()):,} customers.",
            "sql": sql,
            "df": df,
        }

    # Special intent: experiment lift per assigned user
    if "lift" in q or "per user" in q or "per assigned" in q:
        o_where = where_sql
        for col in ["city", "period", "is_since_launch", "week_num", "store_id", "promo_code"]:
            o_where = re.sub(rf"\b{col}\b", f"o.{col}", o_where)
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
     AND {o_where}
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

    # Default multi-metric aggregation
    if not group_cols and ("city" in q or "worst" in q or "best" in q or "most" in q):
        group_cols = ["city"]

    # Exact store-cost night views when asking about margin post-launch
    include_store = ("margin" in q or "profit" in q or "burn" in q or "loss" in q or "store cost" in q)
    if include_store and scope_cond == "is_since_launch" and not store_filters and not promo_filters:
        if group_cols == ["city"] and period_cond == " AND period = 'Night'":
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
        if group_cols == ["period"] and not cities:
            sql = f"""
WITH ord AS (
    SELECT period, COUNT(*) AS orders, SUM(gmv) AS gross_gmv, SUM(net_gmv) AS net_gmv,
           SUM(net_revenue) AS net_rev, SUM(rider_cost) AS rider_cost, SUM(packaging_cost) AS pkg_cost
    FROM orders_delivered
    WHERE {where_sql}
    GROUP BY period
),
sc AS (
    SELECT 'Night' AS period, SUM(night_store_cost_inr) AS store_cost FROM store_nights_post
)
SELECT
    o.period,
    o.orders,
    ROUND(o.net_gmv, 2) AS net_gmv_inr,
    ROUND(o.gross_gmv / o.orders, 2) AS aov_inr,
    ROUND(COALESCE(s.store_cost, 0.0) / o.orders, 2) AS store_cost_per_order,
    ROUND((o.net_rev - o.rider_cost - o.pkg_cost - COALESCE(s.store_cost, 0.0)) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.net_rev - o.rider_cost - o.pkg_cost - COALESCE(s.store_cost, 0.0), 2) AS total_contribution_margin_inr
FROM ord o
LEFT JOIN sc s ON o.period = s.period
ORDER BY o.period;
""".strip()
            df = con.execute(sql).df()
            return {
                "summary": f"Night vs. Day contribution margin ({scope_label}), including ₹2,300/night fixed store costs.",
                "sql": sql,
                "df": df,
            }
        if not group_cols and period_cond == " AND period = 'Night'":
            sc_where = f"city IN ({', '.join(repr(c) for c in cities)})" if cities else "TRUE"
            sql = f"""
WITH ord AS (
    SELECT COUNT(*) AS orders, SUM(gmv) AS gross_gmv, SUM(net_gmv) AS net_gmv,
           SUM(net_revenue) AS net_rev, SUM(rider_cost) AS rider_cost, SUM(packaging_cost) AS pkg_cost
    FROM orders_delivered
    WHERE {where_sql}
),
sc AS (
    SELECT SUM(night_store_cost_inr) AS store_cost FROM store_nights_post WHERE {sc_where}
)
SELECT
    o.orders,
    ROUND(o.net_gmv, 2) AS net_gmv_inr,
    ROUND(o.gross_gmv / o.orders, 2) AS aov_inr,
    ROUND(sc.store_cost / o.orders, 2) AS store_cost_per_order,
    ROUND((o.net_rev - o.rider_cost - o.pkg_cost - sc.store_cost) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.net_rev - o.rider_cost - o.pkg_cost - sc.store_cost, 2) AS total_contribution_margin_inr
FROM ord o CROSS JOIN sc;
""".strip()
            df = con.execute(sql).df()
            cm_val = float(df["contribution_margin_per_order"].iloc[0])
            return {
                "summary": f"Night contribution margin ({scope_label}): ₹{cm_val:,.2f}/order across {int(df['orders'].iloc[0]):,} orders (including ₹2,300/night store overhead).",
                "sql": sql,
                "df": df,
            }

    sel_cols = ["COALESCE(promo_code, 'NONE') AS promo_code" if c == "promo_code" else c for c in group_cols]
    grp_select = (", ".join(sel_cols) + ",\n    ") if sel_cols else ""
    grp_by = f"GROUP BY {', '.join(group_cols)}" if group_cols else ""

    asc_hint = any(w in q for w in ["worst", "lowest", "least", "most negative", "bottom", "slowest"])
    direction = "ASC" if asc_hint else "DESC"

    order_by = ""
    if "gmv" in q:
        order_by = f"ORDER BY net_gmv_inr {direction}"
    elif "margin" in q or "profit" in q:
        order_by = f"ORDER BY var_cm_per_order_inr {direction}"
    elif "on-time" in q or "ontime" in q or "sla" in q:
        order_by = f"ORDER BY on_time_pct {direction}"
    elif "refund" in q:
        order_by = f"ORDER BY refund_rate_pct {direction}"
    elif "aov" in q:
        order_by = f"ORDER BY aov_inr {direction}"
    elif "week_num" in group_cols or "hour_ist" in group_cols or "hour_band" in group_cols:
        order_by = f"ORDER BY {group_cols[0]} ASC"
    elif group_cols:
        order_by = f"ORDER BY orders {direction}"

    top_match = re.search(r"\b(?:top|bottom|worst|best)\s+(\d+)\b", q)
    limit_sql = f"\nLIMIT {int(top_match.group(1))}" if top_match else ""

    sql = f"""
SELECT
    {grp_select}COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_inr,
    ROUND(AVG(discount), 2) AS avg_discount_inr,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(100.0 * SUM(refunded_gmv) / NULLIF(SUM(gmv), 0.0), 2) AS refund_rate_pct,
    ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order_inr
FROM orders_delivered
WHERE {where_sql}
{grp_by}
{order_by}{limit_sql};
""".strip()
    df = con.execute(sql).df()
    tot_orders = int(df["orders"].sum()) if not df.empty else 0
    tot_net_gmv = float(df["net_gmv_inr"].sum()) if not df.empty else 0.0
    return {
        "summary": f"Returned {len(df)} row(s) covering {tot_orders:,} delivered orders and ₹{tot_net_gmv:,.2f} Net GMV ({scope_label}, {period_label}).",
        "sql": sql,
        "df": df,
    }
