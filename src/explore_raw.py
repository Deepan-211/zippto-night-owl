"""Read-only exploratory audit of raw Zippto Night Owl CSVs."""
import duckdb
from pathlib import Path

DATA_DIR = Path("dataset")
con = duckdb.connect(":memory:")

print("=== 1. RAW ROW COUNTS ===")
for name in ["orders", "customers", "experiment_assignment", "stores", "riders", "cost_rider_by_hour"]:
    cnt = con.execute(f"SELECT COUNT(*) FROM read_csv_auto('{DATA_DIR / (name + '.csv')}')").fetchone()[0]
    print(f"{name}: {cnt:,}")

print("\n=== 2. ORDERS SCHEMA & SAMPLE ===")
print(con.execute(f"DESCRIBE SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)").df().to_string())

print("\n=== 3. STATUS, IS_TEST, SOURCE_SYSTEM BREAKDOWNS ===")
print(con.execute(f"""
    SELECT status, is_test, source_system, COUNT(*) AS rows,
           COUNT(DISTINCT order_id) AS distinct_orders,
           MIN(CAST(gmv AS DOUBLE)) AS min_gmv,
           MAX(CAST(gmv AS DOUBLE)) AS max_gmv
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    GROUP BY 1, 2, 3
    ORDER BY rows DESC
""").df().to_string())

print("\n=== 4. CITY VALUES IN ORDERS ===")
print(con.execute(f"""
    SELECT '[' || city || ']' AS city_quoted, COUNT(*) AS rows
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    GROUP BY 1
    ORDER BY rows DESC
""").df().to_string())

print("\n=== 5. CREATED_AT PATTERNS BY SOURCE_SYSTEM ===")
print(con.execute(f"""
    SELECT source_system,
           COUNT(*) AS rows,
           SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS ends_with_Z,
           SUM(CASE WHEN created_at LIKE '%T%' THEN 1 ELSE 0 END) AS has_T,
           SUM(CASE WHEN created_at LIKE '%+%' THEN 1 ELSE 0 END) AS has_plus,
           MIN(created_at) AS min_ts,
           MAX(created_at) AS max_ts
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    GROUP BY 1
""").df().to_string())

print("\n=== 6. DUPLICATE CHECKS ===")
print(con.execute(f"""
    WITH raw AS (
        SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    ),
    exact_dups AS (
        SELECT COUNT(*) AS cnt FROM (SELECT *, COUNT(*) AS c FROM raw GROUP BY ALL HAVING c > 1)
    ),
    by_order_status AS (
        SELECT order_id, status, COUNT(*) AS c FROM raw GROUP BY 1, 2 HAVING c > 1
    ),
    by_order AS (
        SELECT order_id, COUNT(*) AS c FROM raw GROUP BY 1 HAVING c > 1
    )
    SELECT (SELECT COUNT(*) FROM raw) AS total_rows,
           (SELECT COUNT(DISTINCT order_id) FROM raw) AS distinct_order_ids,
           (SELECT COUNT(*) FROM by_order) AS order_ids_with_gt1_row,
           (SELECT COUNT(*) FROM by_order_status) AS order_status_pairs_with_gt1_row
""").df().to_string())

print("\n=== 7. MULTI-ROW ORDER_ID PATTERNS ===")
print(con.execute(f"""
    WITH raw AS (SELECT * FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)),
    multi AS (
        SELECT order_id, LIST(status ORDER BY status) AS statuses, COUNT(*) AS n
        FROM raw GROUP BY 1 HAVING n > 1
    )
    SELECT statuses, COUNT(*) AS order_count
    FROM multi GROUP BY 1 ORDER BY order_count DESC LIMIT 20
""").df().to_string())

print("\n=== 8. PROMO_CODE, DISCOUNT, DELIVERY_FEE, PROMISED/DELIVERED MINUTES ===")
print(con.execute(f"""
    SELECT promo_code, COUNT(*) AS rows,
           MIN(CAST(discount AS DOUBLE)) AS min_disc,
           MAX(CAST(discount AS DOUBLE)) AS max_disc,
           MIN(CAST(delivery_fee AS DOUBLE)) AS min_fee,
           MAX(CAST(delivery_fee AS DOUBLE)) AS max_fee
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    GROUP BY 1 ORDER BY rows DESC
""").df().to_string())

print("\n=== 9. NULL CHECKS ON DELIVERED NON-TEST ORDERS ===")
print(con.execute(f"""
    SELECT
        COUNT(*) AS total,
        SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_cust,
        SUM(CASE WHEN store_id IS NULL THEN 1 ELSE 0 END) AS null_store,
        SUM(CASE WHEN rider_id IS NULL THEN 1 ELSE 0 END) AS null_rider,
        SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS null_deliv_min,
        SUM(CASE WHEN promised_minutes IS NULL THEN 1 ELSE 0 END) AS null_prom_min
    FROM read_csv_auto('{DATA_DIR / 'orders.csv'}', all_varchar=true)
    WHERE status = 'DELIVERED' AND is_test = 'False'
""").df().to_string())

print("\n=== 10. EXPERIMENT ASSIGNMENT & CUSTOMERS CHECK ===")
print(con.execute(f"""
    SELECT experiment_group, COUNT(*) AS users, MIN(assigned_at) AS min_dt, MAX(assigned_at) AS max_dt
    FROM read_csv_auto('{DATA_DIR / 'experiment_assignment.csv'}', all_varchar=true)
    GROUP BY 1
""").df().to_string())
print(con.execute(f"""
    SELECT city, COUNT(*) AS custs, MIN(signup_date) AS min_su, MAX(signup_date) AS max_su
    FROM read_csv_auto('{DATA_DIR / 'customers.csv'}', all_varchar=true)
    GROUP BY 1
""").df().to_string())
