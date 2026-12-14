# Domain cheat sheet

From `inventory.db` on 2026-12-14. Recompute with `python3 week0/inventory_policy.py`.

**On hand** is in the building. **Allocated** is already promised. **Available** = on hand − allocated. Hex Bolt is 40 on hand and 15 available, because 25 are on SO-2401.

**Lead time** is the shortest `lead_time_days` among suppliers with `approved = 1`. Gasket has a 3-day quote from Unverified Parts Co. That supplier is not approved, so the math uses Pacific Seals at 6 days.

**Safety stock** covers demand while a buy is in transit. **Reorder point** = demand during the lead time + safety stock. The `products` table already stores both. Those stored numbers are the policy. The calculated numbers are a proposal from the order history.

**Days of supply** = stock ÷ recent daily demand. **Unit fill rate** = units shipped ÷ units ordered. **OTIF** = orders delivered on or before the promise date with every line shipped in full.

## Formulas

Window: 2026-10-20 through 2026-12-14 (56 days, the whole history). Factor 1.65 stands for about a 95% chance of covering lead-time demand if demand were steady. Each of these SKUs was ordered once, so most days are zero. Round safety stock and reorder point up to whole units.

- Average daily demand = units ordered ÷ 56
- Safety stock = 1.65 × (standard deviation of daily demand) × √(lead time)
- Reorder point = average daily demand × lead time + safety stock
- Days of supply = on hand ÷ average daily demand

Gasket: 15 units ÷ 56 days = 0.268 a day. Daily standard deviation = 2.004. √6 = 2.449. Safety stock = 1.65 × 2.004 × 2.449 = 8.10, rounded up to 9. Lead-time demand = 1.61. Reorder point = 9.71, rounded up to 10. Stored reorder point is 120, on hand is 0, and SO-2404 is backordered. The stockout agrees with 120. It does not agree with 10 built from one order.

## Five SKUs

| SKU | On hand | Available | Approved lead time | Calc. SS | Calc. ROP | Stored SS | Stored ROP | Days on hand | Days available |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| SKU-008 Gasket | 0 | 0 | 6 days, Pacific, MOQ 100 | 9 | 10 | 30 | 120 | 0 | 0 |
| SKU-001 Hex Bolt | 40 | 15 | 7 days, Apex, MOQ 200 | 15 | 18 | 25 | 100 | 89.6 | 33.6 |
| SKU-012 O-Ring | 149 | 109 | 5 days, Apex, MOQ 200 | 20 | 24 | 40 | 150 | 208.6 | 152.6 |
| SKU-006 Copper Wire | 15 | 5 | 12 days, Northwire, MOQ 50 | 8 | 10 | 15 | 60 | 84.0 | 28.0 |
| SKU-004 Cotter Pin | 12 | 2 | 7 days, Apex, MOQ 100 | 6 | 8 | 12 | 50 | 67.2 | 11.2 |

The MOQ is part of the buy. Pacific's gasket minimum is 100 against a calculated reorder point of 10. Apex's hex-bolt minimum is 200 against a calculated reorder point of 18.

## November 2026

`week0/service_metrics.sql` uses the previous calendar month. Both orders shipped complete and arrived a day early.

| Order | Ordered | Shipped | Fill rate | Delivered | Promised | OTIF |
|---|---:|---:|---:|---|---|---|
| SO-2390 | 54 | 54 | 1.00 | 2026-11-11 | 2026-11-12 | yes |
| SO-2395 | 108 | 108 | 1.00 | 2026-11-25 | 2026-11-26 | yes |

Unit fill rate = 162 / 162 = **1.00**. OTIF = 2 / 2 = **1.00**.

December is excluded. Its promises are 18–22 December, so those orders are not late on 14 December. Two units have shipped so far, on the partial sprocket line of SO-2402. Fill rate on an open month is "shipped so far," not a grade.

Draft a shortage list. Do not send a purchase order, do not buy from an unapproved supplier, and do not replace a stored reorder point with the calculated one. PA-001 asks for another 500 Apex gaskets while PO-5001 already has 500, due 22 December. The rules are in `user_stories.md`.
