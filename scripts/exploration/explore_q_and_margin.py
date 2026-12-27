"""Check margin formulas, store-night distribution, and preliminary 12 questions."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

con.execute(f"""
CREATE TEMP TABLE raw_orders AS
SELECT
    order_id, customer_id, store_id, rider_id,
    CASE
        WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
        WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
        WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    CASE
        WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
        ELSE CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    source_system, status,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    promo_code,
    CAST(promised_minutes AS DOUBLE) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    (is_test = 'True') AS is_test
FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true);

CREATE TEMP TABLE clean_all AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END, created_at_ist) AS rn
    FROM raw_orders
) WHERE rn = 1 AND NOT is_test;

CREATE TEMP TABLE deliv_post AS
SELECT o.*,
       EXTRACT(HOUR FROM o.created_at_ist) AS hr,
       CASE WHEN EXTRACT(HOUR FROM o.created_at_ist) IN (0,1,2,3) THEN 'Night' ELSE 'Day' END AS period,
       r.rider_cost_per_order,
       COALESCE(ref.refund_amt, 0.0) AS refund_amt
FROM clean_all o
JOIN read_csv_auto('{DATA_DIR / 'cost_rider_by_hour.csv'}') r
  ON EXTRACT(HOUR FROM o.created_at_ist) = r.hour
LEFT JOIN (
    SELECT REPLACE(order_id, '-R', '') AS orig_id, ABS(gmv) AS refund_amt
    FROM clean_all WHERE status = 'REFUNDED'
) ref ON o.order_id = ref.orig_id
WHERE o.status = 'DELIVERED'
  AND o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00';
""")

print("=== 1. STORE-NIGHT ORDERS MIN/MAX ===")
print(con.execute("""
    SELECT city, MIN(n) AS min_ord, MAX(n) AS max_ord, COUNT(*) AS sn_cnt
    FROM (
        SELECT city, store_id, CAST(created_at_ist AS DATE) AS dt, COUNT(*) AS n
        FROM deliv_post WHERE period = 'Night' GROUP BY 1, 2, 3
    ) GROUP BY 1
""").df().to_string())

print("\n=== 2. MARGIN PER ORDER: NIGHT vs DAY (BOTH VARIANTS) ===")
print(con.execute("""
    WITH agg AS (
        SELECT period,
               COUNT(*) AS orders,
               SUM(0.22 * (gmv - discount) + delivery_fee) AS net_rev_costsheet,
               SUM(0.22 * (gmv - refund_amt - discount) + delivery_fee) AS net_rev_22ref,
               SUM(0.22 * (gmv - discount) + delivery_fee - refund_amt) AS net_rev_100ref,
               SUM(rider_cost_per_order) AS rider_cost,
               COUNT(*) * 7.0 AS pkg_cost,
               CASE WHEN period = 'Night' THEN 16 * 56 * 2300.0 ELSE 0.0 END AS store_cost
        FROM deliv_post GROUP BY 1
    )
    SELECT period, orders,
           ROUND(net_rev_costsheet / orders, 2) AS avg_net_rev,
           ROUND(rider_cost / orders, 2) AS avg_rider,
           ROUND(pkg_cost / orders, 2) AS avg_pkg,
           ROUND(store_cost / orders, 2) AS avg_store,
           ROUND((net_rev_costsheet - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_costsheet,
           ROUND((net_rev_22ref - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_22ref,
           ROUND((net_rev_100ref - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_100ref
    FROM agg ORDER BY 1
""").df().to_string())

print("\n=== 3. MARGIN PER NIGHT ORDER BY CITY ===")
print(con.execute("""
    WITH agg AS (
        SELECT city,
               COUNT(*) AS orders,
               SUM(0.22 * (gmv - discount) + delivery_fee) AS net_rev_costsheet,
               SUM(0.22 * (gmv - refund_amt - discount) + delivery_fee) AS net_rev_22ref,
               SUM(0.22 * (gmv - discount) + delivery_fee - refund_amt) AS net_rev_100ref,
               SUM(rider_cost_per_order) AS rider_cost,
               COUNT(*) * 7.0 AS pkg_cost,
               4 * 56 * 2300.0 AS store_cost
        FROM deliv_post WHERE period = 'Night' GROUP BY 1
    )
    SELECT city, orders,
           ROUND(net_rev_costsheet / orders, 2) AS avg_net_rev,
           ROUND(rider_cost / orders, 2) AS avg_rider,
           ROUND(store_cost / orders, 2) AS avg_store,
           ROUND((net_rev_costsheet - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_costsheet,
           ROUND((net_rev_22ref - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_22ref,
           ROUND((net_rev_100ref - rider_cost - pkg_cost - store_cost) / orders, 2) AS cm_100ref
    FROM agg ORDER BY cm_costsheet ASC
""").df().to_string())

print("\n=== 4. CHECK EXPERIMENT NIGHT MARGIN BY GROUP ===")
print(con.execute(f"""
    WITH exp AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'experiment_assignment.csv'}'))
    SELECT e.experiment_group,
           COUNT(*) AS night_orders,
           ROUND(AVG(d.gmv), 2) AS aov,
           ROUND(AVG(d.discount), 2) AS avg_disc,
           ROUND(AVG(d.delivery_fee), 2) AS avg_fee,
           ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee - d.rider_cost_per_order - 7.0), 2) AS cm_before_store
    FROM deliv_post d
    JOIN exp e ON d.customer_id = e.customer_id
    WHERE d.period = 'Night'
    GROUP BY 1
""").df().to_string())
