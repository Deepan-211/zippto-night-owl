"""Verify edge cases for Q1-Q12 and hour-band unit economics."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

con.execute(f"""
CREATE TEMP TABLE raw_orders AS
SELECT
    order_id, customer_id, store_id, rider_id,
    city AS city_raw,
    CASE
        WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
        WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
        WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    created_at AS created_at_raw,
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
""")

print("=== 1. CHECK ANY NON-UTC LEGACY_POS OR UTC APP ===")
print(con.execute("""
    SELECT source_system,
           COUNT(*) AS total,
           SUM(CASE WHEN created_at_raw LIKE '%Z' THEN 1 ELSE 0 END) AS has_Z
    FROM raw_orders GROUP BY 1
""").df().to_string())

print("\n=== 2. CHECK PSEUDO-DUPLICATES (SAME cust, ts, gmv, DIFF order_id) AMONG DELIVERED NON-TEST ===")
print(con.execute("""
    WITH dedup AS (
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END) AS rn
            FROM raw_orders
        ) WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED'
    )
    SELECT COUNT(*) AS dup_cust_ts_gmv
    FROM (
        SELECT customer_id, created_at_ist, gmv, COUNT(*) AS c
        FROM dedup GROUP BY 1, 2, 3 HAVING c > 1
    )
""").df().to_string())

print("\n=== 3. CHECK DELIVERED_MINUTES & PROMISED_MINUTES TYPES/TIES ===")
print(con.execute("""
    WITH dedup AS (
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END) AS rn
            FROM raw_orders
        ) WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED'
    )
    SELECT
        SUM(CASE WHEN delivered_minutes <= 0 THEN 1 ELSE 0 END) AS non_pos_deliv,
        SUM(CASE WHEN delivered_minutes != FLOOR(delivered_minutes) THEN 1 ELSE 0 END) AS frac_deliv,
        SUM(CASE WHEN delivered_minutes = promised_minutes THEN 1 ELSE 0 END) AS exact_ties,
        SUM(CASE WHEN delivered_minutes < promised_minutes THEN 1 ELSE 0 END) AS strictly_lt,
        COUNT(*) AS total
    FROM dedup WHERE created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
""").df().to_string())

print("\n=== 4. CHECK 35 PRE-LAUNCH ORDERS WITH POST-LAUNCH REFUND TIMESTAMPS ===")
print(con.execute("""
    WITH dedup AS (
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END) AS rn
            FROM raw_orders
        ) WHERE rn = 1 AND NOT is_test
    ),
    ref AS (SELECT REPLACE(order_id, '-R', '') AS orig_id, created_at_ist AS ref_ts, ABS(gmv) AS ref_amt FROM dedup WHERE status='REFUNDED'),
    orig AS (SELECT order_id, city, created_at_ist AS orig_ts FROM dedup WHERE status='DELIVERED')
    SELECT orig.city, COUNT(*) AS cnt, ROUND(SUM(ref.ref_amt), 2) AS amt
    FROM ref JOIN orig ON ref.orig_id = orig.order_id
    WHERE orig.orig_ts < TIMESTAMP '2026-09-28 00:00:00' AND ref.ref_ts >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY 1
""").df().to_string())

print("\n=== 5. HOUR BAND UNIT ECONOMICS (NIGHT HOURS 0,1,2,3 + DAY BANDS) ===")
print(con.execute(f"""
    WITH dedup AS (
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END) AS rn
            FROM raw_orders
        ) WHERE rn = 1 AND NOT is_test AND status = 'DELIVERED'
    )
    SELECT
        EXTRACT(HOUR FROM d.created_at_ist) AS hr,
        COUNT(*) AS orders,
        ROUND(AVG(d.gmv), 2) AS aov,
        ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee), 2) AS net_rev,
        ROUND(AVG(r.rider_cost_per_order), 2) AS rider_cost,
        7.0 AS pkg_cost,
        ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee - r.rider_cost_per_order - 7.0), 2) AS cm_ex_store
    FROM dedup d
    JOIN read_csv_auto('{DATA_DIR / 'cost_rider_by_hour.csv'}') r ON EXTRACT(HOUR FROM d.created_at_ist) = r.hour
    WHERE d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY 1 ORDER BY 1
""").df().to_string())
