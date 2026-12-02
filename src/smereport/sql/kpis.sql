-- KPI queries. Each block starts with "-- name: <query_name>"; :month is the report month (YYYY-MM).

-- name: monthly_summary
SELECT month,
       ROUND(SUM(amount), 2)                                  AS revenue,
       COUNT(DISTINCT invoice)                                AS invoices,
       SUM(quantity)                                          AS units,
       ROUND(SUM(amount) / COUNT(DISTINCT invoice), 2)        AS avg_invoice_value,
       COUNT(DISTINCT customer)                               AS active_customers
FROM fact_sales
GROUP BY month
ORDER BY month;

-- name: branch_month
SELECT s.city,
       s.month,
       ROUND(SUM(s.amount), 2)                                AS revenue,
       t.target_mad                                           AS target,
       ROUND(SUM(s.amount) / t.target_mad, 4)                 AS attainment
FROM fact_sales s
LEFT JOIN sales_target t ON t.city = s.city AND t.month = s.month
GROUP BY s.city, s.month
ORDER BY s.month, revenue DESC;

-- name: branch_report_month
WITH cur AS (
    SELECT city, SUM(amount) AS revenue, COUNT(DISTINCT invoice) AS invoices
    FROM fact_sales WHERE month = :month GROUP BY city
), prev AS (
    SELECT city, SUM(amount) AS revenue
    FROM fact_sales WHERE month = :previous_month GROUP BY city
)
SELECT cur.city,
       ROUND(cur.revenue, 2)                                         AS revenue,
       cur.invoices,
       t.target_mad                                                  AS target,
       ROUND(cur.revenue / t.target_mad, 4)                          AS attainment,
       ROUND((cur.revenue - prev.revenue) / prev.revenue, 4)         AS growth_vs_previous
FROM cur
LEFT JOIN prev ON prev.city = cur.city
LEFT JOIN sales_target t ON t.city = cur.city AND t.month = :month
ORDER BY revenue DESC;

-- name: category_month
SELECT p.category, s.month, ROUND(SUM(s.amount), 2) AS revenue
FROM fact_sales s JOIN dim_product p USING (product_code)
GROUP BY p.category, s.month
ORDER BY s.month, revenue DESC;

-- name: top_products_month
SELECT p.product_code, p.product_name, p.category,
       SUM(s.quantity) AS units, ROUND(SUM(s.amount), 2) AS revenue
FROM fact_sales s JOIN dim_product p USING (product_code)
WHERE s.month = :month
GROUP BY p.product_code
ORDER BY revenue DESC
LIMIT 10;

-- name: top_customers_month
SELECT customer, city, COUNT(DISTINCT invoice) AS invoices, ROUND(SUM(amount), 2) AS revenue
FROM fact_sales
WHERE month = :month
GROUP BY customer, city
ORDER BY revenue DESC
LIMIT 10;

-- name: payment_mix_month
SELECT payment, COUNT(DISTINCT invoice) AS invoices, ROUND(SUM(amount), 2) AS revenue,
       ROUND(SUM(amount) / (SELECT SUM(amount) FROM fact_sales WHERE month = :month), 4) AS share
FROM fact_sales
WHERE month = :month
GROUP BY payment
ORDER BY revenue DESC;

-- name: data_quality_by_rule
SELECT rule, action, COUNT(*) AS rows
FROM dq_issue
GROUP BY rule, action
ORDER BY CASE action WHEN 'rejected' THEN 0 WHEN 'fixed' THEN 1 ELSE 2 END, rows DESC;

-- name: data_quality_by_file
SELECT file,
       SUM(action = 'rejected') AS rejected,
       SUM(action = 'fixed')    AS fixed
FROM dq_issue
WHERE action <> 'standardised'
GROUP BY file
ORDER BY rejected DESC, fixed DESC;
