"""Deep-dive edge-case audit of raw Zippto Night Owl data."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

print("=== 1. SAMPLE REFUNDED ROWS & ORDER_ID FORMAT ===")
print(con.execute(f"""
    SELECT order_id, customer_id, store_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    WHERE status = 'REFUNDED'
    LIMIT 15
""").df().to_string())

print("\n=== 2. CHECK IF REFUNDED ORDER_IDS LINK TO DELIVERED ORDERS ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    ref AS (SELECT DISTINCT order_id, customer_id, created_at, gmv FROM raw WHERE status = 'REFUNDED'),
    deliv AS (SELECT DISTINCT order_id, customer_id, created_at, gmv FROM raw WHERE status = 'DELIVERED')
    SELECT
        (SELECT COUNT(*) FROM ref) AS distinct_refund_order_ids,
        (SELECT COUNT(*) FROM ref r JOIN deliv d ON r.order_id = d.order_id) AS exact_id_match,
        (SELECT COUNT(*) FROM ref r WHERE r.order_id LIKE '%\\_%' ESCAPE '\\') AS has_underscore,
        (SELECT COUNT(*) FROM ref r JOIN deliv d ON REPLACE(r.order_id, '_R', '') = d.order_id) AS match_strip_R,
        (SELECT COUNT(*) FROM ref r JOIN deliv d ON r.customer_id = d.customer_id AND r.created_at = d.created_at) AS match_cust_ts
""").df().to_string())

print("\n=== 3. REFUNDED DISCOUNT / DELIVERY_FEE / MINUTES VALUES ===")
print(con.execute(f"""
    SELECT
        COUNT(*) AS rows,
        MIN(CAST(gmv AS DOUBLE)) AS min_gmv,
        MAX(CAST(gmv AS DOUBLE)) AS max_gmv,
        MIN(CAST(discount AS DOUBLE)) AS min_disc,
        MAX(CAST(discount AS DOUBLE)) AS max_disc,
        MIN(CAST(delivery_fee AS DOUBLE)) AS min_fee,
        MAX(CAST(delivery_fee AS DOUBLE)) AS max_fee,
        COUNT(DISTINCT promo_code) AS promo_cnt
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    WHERE status = 'REFUNDED'
""").df().to_string())

print("\n=== 4. CHECK EXACT VS NON-EXACT DUPLICATES ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    grp AS (
        SELECT order_id, COUNT(*) AS n, COUNT(DISTINCT (customer_id, store_id, rider_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test)) AS n_distinct_rows
        FROM raw GROUP BY order_id HAVING n > 1
    )
    SELECT n, n_distinct_rows, COUNT(*) AS cnt FROM grp GROUP BY 1, 2
""").df().to_string())

print("\n=== 5. TEST ORDER PATTERNS (is_test, gmv<=5, customer_id) ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true))
    SELECT is_test, COUNT(*) AS rows,
           SUM(CASE WHEN CAST(gmv AS DOUBLE) BETWEEN 0 AND 5 THEN 1 ELSE 0 END) AS small_gmv_rows,
           SUM(CASE WHEN customer_id NOT IN (SELECT customer_id FROM read_csv_auto('{DATA_DIR / 'customers.csv'}')) THEN 1 ELSE 0 END) AS unknown_cust
    FROM raw GROUP BY 1
""").df().to_string())

print("\n=== 6. CHECK SAMPLE UNKNOWN CUSTOMERS OR TEST ORDERS ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true))
    SELECT * FROM raw WHERE is_test = 'True' LIMIT 5
""").df().to_string())

print("\n=== 7. TIMESTAMP CONVERSION TO IST & HOUR DISTRIBUTION ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    ts AS (
        SELECT *,
            CASE
                WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
                ELSE CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM raw
    )
    SELECT
        EXTRACT(HOUR FROM created_at_ist) AS hr_ist,
        COUNT(*) AS all_rows,
        SUM(CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN 1 ELSE 0 END) AS post_launch_rows,
        SUM(CASE WHEN created_at_ist < TIMESTAMP '2026-09-28 00:00:00' THEN 1 ELSE 0 END) AS pre_launch_rows
    FROM ts
    WHERE status = 'DELIVERED' AND is_test = 'False'
    GROUP BY 1 ORDER BY 1
""").df().to_string())

print("\n=== 8. BOUNDARY CHECK: EXACT 04:00:00 IST & MIN/MAX IST DATES ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    ts AS (
        SELECT *,
            CASE
                WHEN created_at LIKE '%Z' THEN (CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes')
                ELSE CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM raw
    )
    SELECT
        MIN(created_at_ist) AS min_ist,
        MAX(created_at_ist) AS max_ist,
        SUM(CASE WHEN EXTRACT(HOUR FROM created_at_ist) = 4 AND EXTRACT(MINUTE FROM created_at_ist) = 0 AND EXTRACT(SECOND FROM created_at_ist) = 0 THEN 1 ELSE 0 END) AS exact_040000,
        SUM(CASE WHEN EXTRACT(HOUR FROM created_at_ist) = 0 AND EXTRACT(MINUTE FROM created_at_ist) = 0 AND EXTRACT(SECOND FROM created_at_ist) = 0 THEN 1 ELSE 0 END) AS exact_000000,
        COUNT(DISTINCT CAST(created_at_ist AS DATE)) AS distinct_dates_all,
        COUNT(DISTINCT CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN CAST(created_at_ist AS DATE) END) AS distinct_dates_post
    FROM ts
    WHERE status = 'DELIVERED' AND is_test = 'False'
""").df().to_string())
