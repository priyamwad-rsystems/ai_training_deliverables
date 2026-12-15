-- Fill rate and OTIF for the previous calendar month.
-- date('now') in this database is 2026-12-14, so last month is November 2026.
--
-- Unit fill rate = units shipped / units ordered.
-- An order is OTIF (on time in full) only when both are true:
--   delivered_date is on or before promised_date, and
--   every line has qty_shipped >= qty_ordered.
-- An open order whose promise date is still in the future is not OTIF yet.
-- It is also not a miss. Leave the current month out of the OTIF score.

WITH last_month AS (
  SELECT date('now', 'start of month', '-1 month') AS start_date,
         date('now', 'start of month') AS end_date
),
orders AS (
  SELECT o.order_id,
         o.order_date,
         o.promised_date,
         o.delivered_date,
         o.status,
         o.warehouse,
         SUM(l.qty_ordered) AS qty_ordered,
         SUM(l.qty_shipped) AS qty_shipped,
         MIN(CASE WHEN l.qty_shipped >= l.qty_ordered THEN 1 ELSE 0 END) AS in_full
  FROM sales_orders o
  JOIN order_lines l ON l.order_id = o.order_id
  JOIN last_month m
    ON o.order_date >= m.start_date
   AND o.order_date < m.end_date
  GROUP BY o.order_id, o.order_date, o.promised_date, o.delivered_date, o.status, o.warehouse
)
SELECT order_id,
       order_date,
       promised_date,
       delivered_date,
       status,
       warehouse,
       qty_ordered,
       qty_shipped,
       ROUND(1.0 * qty_shipped / qty_ordered, 3) AS fill_rate,
       CASE
         WHEN delivered_date IS NOT NULL
          AND delivered_date <= promised_date
          AND in_full = 1
         THEN 1 ELSE 0
       END AS otif
FROM orders
ORDER BY order_date, order_id;

WITH last_month AS (
  SELECT date('now', 'start of month', '-1 month') AS start_date,
         date('now', 'start of month') AS end_date
),
orders AS (
  SELECT o.order_id,
         o.promised_date,
         o.delivered_date,
         SUM(l.qty_ordered) AS qty_ordered,
         SUM(l.qty_shipped) AS qty_shipped,
         MIN(CASE WHEN l.qty_shipped >= l.qty_ordered THEN 1 ELSE 0 END) AS in_full
  FROM sales_orders o
  JOIN order_lines l ON l.order_id = o.order_id
  JOIN last_month m
    ON o.order_date >= m.start_date
   AND o.order_date < m.end_date
  GROUP BY o.order_id, o.promised_date, o.delivered_date
)
SELECT MIN(start_date) AS month_start,
       SUM(qty_ordered) AS units_ordered,
       SUM(qty_shipped) AS units_shipped,
       ROUND(1.0 * SUM(qty_shipped) / SUM(qty_ordered), 3) AS unit_fill_rate,
       SUM(CASE
             WHEN delivered_date IS NOT NULL
              AND delivered_date <= promised_date
              AND in_full = 1
             THEN 1 ELSE 0
           END) AS otif_orders,
       COUNT(*) AS orders,
       ROUND(
         1.0 * SUM(CASE
                     WHEN delivered_date IS NOT NULL
                      AND delivered_date <= promised_date
                      AND in_full = 1
                     THEN 1 ELSE 0
                   END) / COUNT(*),
         3
       ) AS otif
FROM orders
CROSS JOIN last_month;
