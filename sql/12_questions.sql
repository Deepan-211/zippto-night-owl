-- Zippto Night Owl: Canonical SQL Queries for the 12 Business Questions
-- Executed against data/zippto.duckdb (built by src/clean_data.py)

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- name: q01_delivered_orders_16w
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- name: q02_net_gmv_by_city_since_launch
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM orders_delivered
WHERE is_since_launch
GROUP BY city
ORDER BY city_rank;

-- Q3: What share of orders since launch are night orders (%)?
-- name: q03_night_order_share_since_launch
SELECT
    COUNT(*) FILTER (WHERE period = 'Night') AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * COUNT(*) FILTER (WHERE period = 'Night') / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE is_since_launch;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
-- name: q04_aov_night_vs_day_since_launch
SELECT
    period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv_inr
FROM orders_delivered
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
-- name: q05_ontime_pct_night_vs_day_since_launch
SELECT
    period,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 4) AS on_time_pct
FROM orders_delivered
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q6: What is the contribution margin per order for night and for day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?
-- name: q06_contribution_margin_night_vs_day
WITH order_agg AS (
    SELECT
        period,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM orders_delivered
    WHERE is_since_launch
    GROUP BY period
),
store_cost AS (
    SELECT
        'Night' AS period,
        SUM(night_store_cost_inr) AS total_night_store_cost
    FROM store_nights_post
)
SELECT
    o.period,
    o.orders,
    ROUND(o.total_net_revenue / o.orders, 2) AS net_revenue_per_order,
    ROUND(o.total_rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.total_packaging_cost / o.orders, 2) AS packaging_cost_per_order,
    ROUND(COALESCE(s.total_night_store_cost, 0.0) / o.orders, 2) AS night_store_cost_per_order,
    ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - COALESCE(s.total_night_store_cost, 0.0)) / o.orders, 2) AS contribution_margin_per_order
FROM order_agg o
LEFT JOIN store_cost s ON o.period = s.period
ORDER BY o.period;

-- Q7: Which city has the most negative contribution margin per night order?
-- name: q07_most_negative_city_night_margin
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM orders_delivered
    WHERE is_since_launch AND period = 'Night'
    GROUP BY city
),
city_store_cost AS (
    SELECT
        city,
        SUM(night_store_cost_inr) AS total_night_store_cost
    FROM store_nights_post
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    ROUND(o.total_net_revenue / o.night_orders, 2) AS net_revenue_per_order,
    ROUND(o.total_rider_cost / o.night_orders, 2) AS rider_cost_per_order,
    ROUND(o.total_packaging_cost / o.night_orders, 2) AS packaging_cost_per_order,
    ROUND(s.total_night_store_cost / o.night_orders, 2) AS night_store_cost_per_order,
    ROUND((o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost - s.total_night_store_cost) / o.night_orders, 2) AS contribution_margin_per_night_order
FROM city_orders o
JOIN city_store_cost s ON o.city = s.city
ORDER BY contribution_margin_per_night_order ASC;

-- Q8: What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
-- name: q08_night_repeat_rate_since_launch
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE is_since_launch AND period = 'Night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 4) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
-- name: q09_refund_rate_night_vs_day_since_launch
SELECT
    period,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM orders_delivered
WHERE is_since_launch
GROUP BY period
ORDER BY period;

-- Q10: How many duplicate order rows did you remove?
-- name: q10_duplicate_order_rows_removed
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM orders_raw;

-- Q11: How many raw rows have timestamps stamped in UTC?
-- name: q11_raw_rows_in_utc
SELECT
    COUNT(*) AS raw_rows_stamped_utc
FROM orders_raw
WHERE is_utc_raw;

-- Q12: Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?
-- name: q12_experiment_night_orders_per_user
WITH user_orders AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
      ON e.customer_id = o.customer_id
     AND o.is_since_launch
     AND o.period = 'Night'
    GROUP BY e.customer_id, e.experiment_group
),
group_stats AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_user
    FROM user_orders
    GROUP BY experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(100.0 * (
        MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
        / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
        - 1.0
    ), 4) AS lift_pct_free_vs_control
FROM group_stats
ORDER BY experiment_group;
