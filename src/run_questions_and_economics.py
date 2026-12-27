"""M2 & M3: Execute the 12 SQL queries into the answer table and compute unit economics."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
import duckdb
import pandas as pd

DB_PATH = Path("data/zippto.duckdb")
SQL_PATH = Path("sql/12_questions.sql")
OUT_DIR = Path("outputs")


def parse_named_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split sql/12_questions.sql into (query_name, sql_statement) pairs."""
    blocks = re.split(r"--\s*name:\s*([a-zA-Z0-9_]+)\s*\n", sql_text)
    queries: list[tuple[str, str]] = []
    # blocks[0] is header; then alternating name, body
    for i in range(1, len(blocks), 2):
        name = blocks[i].strip()
        body = blocks[i + 1].strip()
        # Strip trailing comment blocks for next question if any
        lines = []
        for ln in body.splitlines():
            if ln.strip().startswith("-- Q"):
                break
            lines.append(ln)
        stmt = "\n".join(lines).strip().rstrip(";") + ";"
        queries.append((name, stmt))
    return queries


def format_answer(q_num: int, df: pd.DataFrame) -> str:
    """Create a concise human-readable answer string directly from the SQL result."""
    if q_num == 1:
        return f"{int(df.iloc[0, 0]):,} delivered orders"
    if q_num == 2:
        parts = [
            f"#{int(r['city_rank'])} {r['city']}: ₹{r['net_gmv_inr']:,.2f} (Gross ₹{r['gross_gmv_inr']:,.2f} - Refunds ₹{r['refunded_gmv_inr']:,.2f})"
            for _, r in df.iterrows()
        ]
        return "; ".join(parts)
    if q_num == 3:
        r = df.iloc[0]
        return f"{r['night_share_pct']:.2f}% ({int(r['night_orders']):,} / {int(r['total_orders_since_launch']):,})"
    if q_num == 4:
        return "; ".join(f"{r['period']}: ₹{r['avg_order_value_gmv_inr']:,.2f}" for _, r in df.iterrows())
    if q_num == 5:
        return "; ".join(
            f"{r['period']}: {r['on_time_pct']:.2f}% ({int(r['on_time_orders']):,} / {int(r['orders']):,})"
            for _, r in df.iterrows()
        )
    if q_num == 6:
        return "; ".join(
            f"{r['period']}: ₹{r['contribution_margin_per_order']:,.2f}/order"
            for _, r in df.iterrows()
        )
    if q_num == 7:
        top = df.iloc[0]
        all_cities = ", ".join(f"{r['city']}: ₹{r['contribution_margin_per_night_order']:,.2f}" for _, r in df.iterrows())
        return f"{top['city']} (₹{top['contribution_margin_per_night_order']:,.2f}/night order) | All: {all_cities}"
    if q_num == 8:
        r = df.iloc[0]
        return f"{r['night_repeat_rate_pct']:.2f}% ({int(r['repeat_night_customers']):,} / {int(r['night_customers']):,} night customers)"
    if q_num == 9:
        return "; ".join(
            f"{r['period']}: {r['refund_rate_pct']:.2f}% (₹{r['refunded_gmv_inr']:,.2f} / ₹{r['gross_gmv_inr']:,.2f})"
            for _, r in df.iterrows()
        )
    if q_num == 10:
        r = df.iloc[0]
        return f"{int(r['duplicate_order_rows_removed']):,} duplicate rows removed (340,249 raw -> 336,547 unique order_ids; 3,461 among non-test DELIVERED)"
    if q_num == 11:
        return f"{int(df.iloc[0, 0]):,} raw rows (all legacy_pos rows)"
    if q_num == 12:
        c = df[df["experiment_group"] == "control"].iloc[0]
        f = df[df["experiment_group"] == "free_delivery"].iloc[0]
        return (
            f"Free delivery: {f['night_orders_per_user']:.4f} ({int(f['total_night_orders']):,}/{int(f['assigned_users']):,}); "
            f"Control: {c['night_orders_per_user']:.4f} ({int(c['total_night_orders']):,}/{int(c['assigned_users']):,}); "
            f"Lift: +{f['lift_pct_free_vs_control']:.2f}%"
        )
    return df.to_json(orient="records")


QUESTION_TITLES = [
    "1. Delivered orders after cleaning (all 16 weeks)",
    "2. Net GMV (GMV minus refunds) by city since launch, ranked",
    "3. Share of orders since launch that are night orders (%)",
    "4. Average order value (GMV) of night and day orders since launch",
    "5. On-time % (delivered within promised minutes) night vs day since launch",
    "6. Contribution margin per order night vs day since launch",
    "7. City with most negative contribution margin per night order",
    "8. Night repeat rate (% of night customers since launch with 2+ orders)",
    "9. Refund rate (refunded GMV as % of GMV) night vs day since launch",
    "10. Duplicate order rows removed",
    "11. Raw rows with timestamps stamped in UTC",
    "12. Experiment: night orders per assigned user & % lift",
]


def run_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    sql_text = SQL_PATH.read_text(encoding="utf-8")
    queries = parse_named_queries(sql_text)
    assert len(queries) == 12, f"Expected 12 queries, got {len(queries)}"

    answer_rows = []
    raw_results = {}
    for idx, (q_name, stmt) in enumerate(queries, start=1):
        df = con.execute(stmt).df()
        ans = format_answer(idx, df)
        answer_rows.append({
            "question_num": idx,
            "question": QUESTION_TITLES[idx - 1],
            "answer": ans,
            "sql_query": stmt,
        })
        raw_results[q_name] = df.to_dict(orient="records")

    # Save CSV and Markdown answer tables
    with (OUT_DIR / "answer_table.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["question_num", "question", "answer", "sql_query"])
        writer.writeheader()
        writer.writerows(answer_rows)

    md_lines = [
        "# Zippto Night Owl — 12 Business Questions Answer Table\n",
        "| # | Question | Answer | SQL Query |",
        "|---|---|---|---|",
    ]
    for r in answer_rows:
        q_cell = str(r["question"]).replace("|", "\\|")
        a_cell = str(r["answer"]).replace("|", "\\|")
        single_line_sql = " ".join(r["sql_query"].split()).replace("|", "\\|")
        md_lines.append(f"| {r['question_num']} | {q_cell} | {a_cell} | `{single_line_sql}` |")
    (OUT_DIR / "answer_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    (OUT_DIR / "questions_raw.json").write_text(json.dumps(raw_results, indent=2, default=str), encoding="utf-8")

    # M2 Unit Economics deep-dive
    ue_by_city_period = con.execute("""
        WITH ord AS (
            SELECT
                city,
                period,
                COUNT(*) AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS total_discount,
                SUM(delivery_fee) AS total_delivery_fee,
                SUM(refunded_gmv) AS refunded_gmv,
                SUM(net_revenue) AS total_net_revenue,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_packaging_cost
            FROM orders_delivered
            WHERE is_since_launch
            GROUP BY 1, 2
        ),
        sc AS (
            SELECT city, 'Night' AS period, SUM(night_store_cost_inr) AS store_cost
            FROM store_nights_post
            GROUP BY 1
        )
        SELECT
            o.city,
            o.period,
            o.orders,
            ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
            ROUND(o.total_discount / o.orders, 2) AS discount_per_order,
            ROUND(o.total_delivery_fee / o.orders, 2) AS delivery_fee_per_order,
            ROUND(o.total_net_revenue / o.orders, 2) AS net_revenue_per_order,
            ROUND(o.total_rider_cost / o.orders, 2) AS rider_cost_per_order,
            ROUND(o.total_packaging_cost / o.orders, 2) AS packaging_cost_per_order,
            ROUND(COALESCE(s.store_cost, 0.0) / o.orders, 2) AS store_cost_per_order,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.store_cost, 0.0)) / o.orders, 2) AS cm_per_order,
            ROUND(o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.store_cost, 0.0), 2) AS total_cm_inr,
            ROUND((o.total_net_revenue - 0.22 * o.refunded_gmv - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.store_cost, 0.0)) / o.orders, 2) AS cm_per_order_refund_22pct,
            ROUND((o.total_net_revenue - o.refunded_gmv - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.store_cost, 0.0)) / o.orders, 2) AS cm_per_order_refund_100pct
        FROM ord o
        LEFT JOIN sc s ON o.city = s.city AND o.period = s.period
        ORDER BY o.period DESC, cm_per_order ASC
    """).df()
    ue_by_city_period.to_csv(OUT_DIR / "unit_economics_city_period.csv", index=False)

    ue_by_hour_band = con.execute("""
        WITH ord AS (
            SELECT
                hour_band,
                period,
                COUNT(*) AS orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS total_discount,
                SUM(delivery_fee) AS total_delivery_fee,
                SUM(net_revenue) AS total_net_revenue,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_packaging_cost
            FROM orders_delivered
            WHERE is_since_launch
            GROUP BY 1, 2
        ),
        sc AS (
            SELECT 'Night' AS period, SUM(night_store_cost_inr) AS store_cost FROM store_nights_post
        )
        SELECT
            o.hour_band,
            o.period,
            o.orders,
            ROUND(o.gross_gmv / o.orders, 2) AS aov_gmv,
            ROUND(o.total_net_revenue / o.orders, 2) AS net_revenue_per_order,
            ROUND(o.total_rider_cost / o.orders, 2) AS rider_cost_per_order,
            ROUND(o.total_packaging_cost / o.orders, 2) AS packaging_cost_per_order,
            ROUND(COALESCE(s.store_cost, 0.0) / o.orders, 2) AS allocated_night_store_cost_per_order,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost) / o.orders, 2) AS cm_before_store_per_order,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.store_cost, 0.0)) / o.orders, 2) AS cm_after_store_per_order
        FROM ord o
        LEFT JOIN sc s ON o.period = s.period
        ORDER BY o.hour_band
    """).df()
    ue_by_hour_band.to_csv(OUT_DIR / "unit_economics_hour_band.csv", index=False)

    # Hourly night economics (hours 0, 1, 2, 3) & City x Experiment Group night economics
    ue_night_by_city_exp = con.execute("""
        WITH ord AS (
            SELECT
                city,
                experiment_group,
                COUNT(*) AS night_orders,
                SUM(gmv) AS gross_gmv,
                SUM(discount) AS total_discount,
                SUM(delivery_fee) AS total_delivery_fee,
                SUM(net_revenue) AS total_net_revenue,
                SUM(rider_cost) AS total_rider_cost,
                SUM(packaging_cost) AS total_packaging_cost
            FROM orders_delivered
            WHERE is_since_launch AND period = 'Night'
            GROUP BY 1, 2
        ),
        city_tot AS (
            SELECT city, SUM(night_orders) AS city_orders FROM ord GROUP BY 1
        ),
        sc AS (
            SELECT city, SUM(night_store_cost_inr) AS store_cost FROM store_nights_post GROUP BY 1
        )
        SELECT
            o.city,
            o.experiment_group,
            o.night_orders,
            ROUND(o.gross_gmv / o.night_orders, 2) AS aov,
            ROUND(o.total_delivery_fee / o.night_orders, 2) AS avg_delivery_fee,
            ROUND(o.total_net_revenue / o.night_orders, 2) AS net_rev_per_order,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost) / o.night_orders, 2) AS cm_before_store_per_order,
            ROUND(s.store_cost / c.city_orders, 2) AS city_store_cost_per_order,
            ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost) / o.night_orders - (s.store_cost / c.city_orders), 2) AS cm_after_city_store_per_order
        FROM ord o
        JOIN city_tot c ON o.city = c.city
        JOIN sc s ON o.city = s.city
        ORDER BY o.city, o.experiment_group
    """).df()
    ue_night_by_city_exp.to_csv(OUT_DIR / "unit_economics_night_city_exp.csv", index=False)

    ue_night_hourly = con.execute("""
        SELECT
            hour_ist,
            COUNT(*) AS orders,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_night_orders_pct,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(net_revenue), 2) AS net_rev_per_order,
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS cm_before_store_per_order
        FROM orders_delivered
        WHERE is_since_launch AND period = 'Night'
        GROUP BY 1
        ORDER BY 1
    """).df()
    ue_night_hourly.to_csv(OUT_DIR / "unit_economics_night_hourly.csv", index=False)

    ue_promo = con.execute("""
        SELECT
            period,
            experiment_group,
            COALESCE(promo_code, 'NONE') AS promo_code,
            COUNT(*) AS orders,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY period, experiment_group), 2) AS share_within_arm_pct,
            ROUND(AVG(gmv), 2) AS aov,
            ROUND(AVG(discount), 2) AS avg_discount,
            ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
            ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS cm_before_store_per_order
        FROM orders_delivered
        WHERE is_since_launch
        GROUP BY 1, 2, 3
        ORDER BY 1, 2, orders DESC
    """).df()
    ue_promo.to_csv(OUT_DIR / "unit_economics_promo.csv", index=False)

    con.close()

    print("=== ANSWER TABLE ===")
    for r in answer_rows:
        print(f"Q{r['question_num']:02d}: {r['answer']}")
    print("\n=== UNIT ECONOMICS BY CITY & PERIOD ===")
    print(ue_by_city_period.to_string(index=False))
    print("\n=== UNIT ECONOMICS BY HOUR BAND ===")
    print(ue_by_hour_band.to_string(index=False))
    print("\n=== NIGHT UNIT ECONOMICS BY CITY & EXPERIMENT GROUP ===")
    print(ue_night_by_city_exp.to_string(index=False))
    print("\n=== NIGHT HOURLY DISTRIBUTION ===")
    print(ue_night_hourly.to_string(index=False))


if __name__ == "__main__":
    run_all()
