"""Check store-nights, refund impact on margin, delivery fees by experiment group, and tie boundaries."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

con.execute(f"""
CREATE TEMP TABLE raw_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    CASE
        WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
        WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
        WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city_clean,
    CASE
        WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
        ELSE CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    source_system,
    status,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    promo_code,
    CAST(promised_minutes AS DOUBLE) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    (is_test = 'True') AS is_test
FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true);
""")

con.execute(f"""
CREATE TEMP TABLE clean_all AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END, created_at_ist) AS rn
    FROM raw_orders
) WHERE rn = 1 AND NOT is_test;
""")

print("=== 1. CLEANED ROW COUNTS BY STATUS ===")
print(con.execute("SELECT status, COUNT(*) AS cnt FROM clean_all GROUP BY 1").df().to_string())

print("\n=== 2. CHECK NIGHT ORDERS BY STORE night_enabled FLAG ===")
print(con.execute(f"""
    SELECT s.night_enabled, s.city, COUNT(*) AS night_orders
    FROM clean_all o
    JOIN read_csv_auto('{DATA_DIR / 'stores.csv'}') s ON o.store_id = s.store_id
    WHERE o.status = 'DELIVERED'
      AND o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
      AND EXTRACT(HOUR FROM o.created_at_ist) IN (0, 1, 2, 3)
    GROUP BY 1, 2 ORDER BY 1, 2
""").df().to_string())

print("\n=== 3. STORE-NIGHTS WITH ORDERS vs TOTAL 896 NIGHT-ENABLED STORE-NIGHTS ===")
print(con.execute(f"""
    WITH dates AS (
        SELECT CAST(d AS DATE) AS dt
        FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') AS t(d)
    ),
    night_stores AS (
        SELECT store_id, city FROM read_csv_auto('{DATA_DIR / 'stores.csv'}') WHERE night_enabled = true
    ),
    grid AS (
        SELECT n.store_id, n.city, d.dt FROM night_stores n CROSS JOIN dates d
    ),
    ord_sn AS (
        SELECT store_id, CAST(created_at_ist AS DATE) AS dt, COUNT(*) AS n_orders
        FROM clean_all
        WHERE status = 'DELIVERED'
          AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
          AND EXTRACT(HOUR FROM created_at_ist) IN (0, 1, 2, 3)
        GROUP BY 1, 2
    )
    SELECT g.city,
           COUNT(*) AS total_store_nights,
           SUM(CASE WHEN COALESCE(o.n_orders, 0) = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights,
           SUM(COALESCE(o.n_orders, 0)) AS total_night_orders,
           ROUND(AVG(COALESCE(o.n_orders, 0)), 2) AS avg_orders_per_store_night
    FROM grid g
    LEFT JOIN ord_sn o ON g.store_id = o.store_id AND g.dt = o.dt
    GROUP BY 1 ORDER BY 1
""").df().to_string())

print("\n=== 4. CHECK DELIVERY_FEE & NIGHT/DAY BY EXPERIMENT GROUP (POST-LAUNCH) ===")
print(con.execute(f"""
    SELECT e.experiment_group,
           CASE WHEN EXTRACT(HOUR FROM o.created_at_ist) IN (0,1,2,3) THEN 'Night' ELSE 'Day' END AS period,
           COUNT(*) AS orders,
           ROUND(AVG(o.delivery_fee), 2) AS avg_fee,
           MIN(o.delivery_fee) AS min_fee,
           MAX(o.delivery_fee) AS max_fee
    FROM clean_all o
    JOIN read_csv_auto('{DATA_DIR / 'experiment_assignment.csv'}') e ON o.customer_id = e.customer_id
    WHERE o.status = 'DELIVERED' AND o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY 1, 2 ORDER BY 1, 2
""").df().to_string())

print("\n=== 5. REFUND RATE & REFUND IMPACT ON MARGIN (POST-LAUNCH) ===")
print(con.execute(f"""
    WITH deliv AS (
        SELECT *,
               CASE WHEN EXTRACT(HOUR FROM created_at_ist) IN (0,1,2,3) THEN 'Night' ELSE 'Day' END AS period
        FROM clean_all
        WHERE status = 'DELIVERED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    ),
    ref AS (
        SELECT REPLACE(order_id, '-R', '') AS orig_order_id, ABS(gmv) AS refund_amt
        FROM clean_all WHERE status = 'REFUNDED'
    )
    SELECT d.period,
           COUNT(*) AS orders,
           COUNT(r.orig_order_id) AS refunded_orders,
           ROUND(SUM(d.gmv), 2) AS gross_gmv,
           ROUND(SUM(COALESCE(r.refund_amt, 0)), 2) AS refunded_gmv,
           ROUND(100.0 * SUM(COALESCE(r.refund_amt, 0)) / SUM(d.gmv), 4) AS refund_rate_pct,
           ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee), 2) AS avg_net_rev_no_ref,
           ROUND(AVG(0.22 * (d.gmv - COALESCE(r.refund_amt, 0) - d.discount) + d.delivery_fee), 2) AS avg_net_rev_22pct_ref,
           ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee - COALESCE(r.refund_amt, 0)), 2) AS avg_net_rev_full_ref
    FROM deliv d
    LEFT JOIN ref r ON d.order_id = r.orig_order_id
    GROUP BY 1
""").df().to_string())

print("\n=== 6. STORE CITY vs ORDER CITY CONSISTENCY ===")
print(con.execute(f"""
    SELECT COUNT(*) AS mismatches
    FROM clean_all o
    JOIN read_csv_auto('{DATA_DIR / 'stores.csv'}') s ON o.store_id = s.store_id
    WHERE o.city_clean != s.city
""").df().to_string())
