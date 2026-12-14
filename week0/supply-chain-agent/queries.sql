-- Operational reads against inventory.db.
-- "Last 30 days" is relative to date('now'). Units sold are quantities ordered.

-- 1. SKUs below reorder point
SELECT p.sku, p.name, s.warehouse, s.on_hand, p.reorder_point,
       p.reorder_point - s.on_hand AS shortfall
FROM products p
JOIN stock_levels s ON s.sku = p.sku
WHERE s.on_hand < p.reorder_point
ORDER BY shortfall DESC, p.sku;

-- 2. Top 5 SKUs by units sold in the last 30 days
SELECT l.sku, p.name, SUM(l.qty_ordered) AS units_sold
FROM order_lines l
JOIN sales_orders o ON o.order_id = l.order_id
JOIN products p ON p.sku = l.sku
WHERE o.order_date >= date('now', '-30 days')
GROUP BY l.sku, p.name
ORDER BY units_sold DESC, l.sku
LIMIT 5;

-- 3. Orders shipped late
SELECT order_id, warehouse, status, promised_date, delivered_date,
       CAST(julianday(delivered_date) - julianday(promised_date) AS INTEGER) AS days_late
FROM sales_orders
WHERE delivered_date IS NOT NULL
  AND delivered_date > promised_date
ORDER BY days_late DESC, order_id;

-- 4. Stock value per warehouse
SELECT s.warehouse, w.name, w.city,
       ROUND(SUM(s.on_hand * p.unit_cost), 2) AS on_hand_value,
       ROUND(SUM((s.on_hand - s.allocated) * p.unit_cost), 2) AS available_value
FROM stock_levels s
JOIN products p ON p.sku = s.sku
JOIN warehouses w ON w.code = s.warehouse
GROUP BY s.warehouse, w.name, w.city
ORDER BY on_hand_value DESC;

-- 5. Available quantity at or below safety stock
SELECT p.sku, p.name, s.warehouse,
       s.on_hand - s.allocated AS available, p.safety_stock
FROM products p
JOIN stock_levels s ON s.sku = p.sku
WHERE s.on_hand - s.allocated <= p.safety_stock
ORDER BY (p.safety_stock - (s.on_hand - s.allocated)) DESC, p.sku;

-- 6. Open lines whose remaining quantity exceeds on-hand stock
SELECT o.order_id, o.status, o.warehouse, l.sku, p.name,
       l.qty_ordered - l.qty_shipped AS qty_remaining, s.on_hand
FROM sales_orders o
JOIN order_lines l ON l.order_id = o.order_id
JOIN products p ON p.sku = l.sku
JOIN stock_levels s ON s.sku = l.sku AND s.warehouse = o.warehouse
WHERE o.status IN ('open', 'partial', 'backordered')
  AND l.qty_shipped < l.qty_ordered
  AND (l.qty_ordered - l.qty_shipped) > s.on_hand
ORDER BY o.order_id, l.line_no;

-- 7. Shortest-lead-time approved supplier for each SKU below its reorder point
SELECT p.sku, p.name, s.on_hand, p.reorder_point,
       sup.id AS supplier_id, sup.name AS supplier_name,
       si.lead_time_days, si.moq, si.unit_price
FROM products p
JOIN stock_levels s ON s.sku = p.sku
JOIN supplier_items si ON si.sku = p.sku
JOIN suppliers sup ON sup.id = si.supplier_id
WHERE s.on_hand < p.reorder_point
  AND sup.approved = 1
  AND si.lead_time_days = (
    SELECT MIN(si2.lead_time_days)
    FROM supplier_items si2
    JOIN suppliers sup2 ON sup2.id = si2.supplier_id
    WHERE si2.sku = p.sku
      AND sup2.approved = 1
  )
ORDER BY p.sku, si.unit_price;

-- 8. Open purchase orders
SELECT po.po_id, po.supplier_id, po.expected_date, po.total_value,
       pl.sku, pl.qty, pl.unit_price,
       CAST(julianday(po.expected_date) - julianday('now') AS INTEGER) AS days_until_due
FROM purchase_orders po
JOIN po_lines pl ON pl.po_id = po.po_id
WHERE po.status = 'open'
ORDER BY po.expected_date, po.po_id, pl.sku;

-- 9. Fill rate by sales order
SELECT o.order_id, o.status, o.warehouse,
       SUM(l.qty_ordered) AS qty_ordered,
       SUM(l.qty_shipped) AS qty_shipped,
       ROUND(1.0 * SUM(l.qty_shipped) / SUM(l.qty_ordered), 3) AS fill_rate
FROM sales_orders o
JOIN order_lines l ON l.order_id = o.order_id
GROUP BY o.order_id, o.status, o.warehouse
ORDER BY fill_rate, o.order_id;

-- 10. Unshipped demand that on-hand stock cannot cover, with open PO quantity
WITH demand AS (
  SELECT l.sku, SUM(l.qty_ordered - l.qty_shipped) AS unshipped_qty
  FROM order_lines l
  JOIN sales_orders o ON o.order_id = l.order_id
  WHERE o.status IN ('open', 'partial', 'backordered')
    AND l.qty_shipped < l.qty_ordered
  GROUP BY l.sku
),
on_hand AS (
  SELECT sku, SUM(on_hand) AS on_hand
  FROM stock_levels
  GROUP BY sku
),
inbound AS (
  SELECT pl.sku, SUM(pl.qty) AS inbound_qty
  FROM po_lines pl
  JOIN purchase_orders po ON po.po_id = pl.po_id
  WHERE po.status = 'open'
  GROUP BY pl.sku
)
SELECT p.sku, p.name, d.unshipped_qty, h.on_hand,
       COALESCE(i.inbound_qty, 0) AS inbound_qty,
       d.unshipped_qty - h.on_hand AS short_qty
FROM demand d
JOIN products p ON p.sku = d.sku
JOIN on_hand h ON h.sku = d.sku
LEFT JOIN inbound i ON i.sku = d.sku
WHERE d.unshipped_qty > h.on_hand
ORDER BY short_qty DESC, p.sku;
