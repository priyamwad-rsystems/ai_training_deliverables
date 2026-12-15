Draft a shortage list for a person to review. Do not send a purchase order. Do not buy from a supplier whose approved flag is 0. Do not replace a stored reorder point with a calculated one.

Use only the rows in this message. For each SKU give sku, name, warehouse, on_hand, reorder_point, and shortfall (reorder_point minus on_hand). Sort by shortfall, largest first.

If an open purchase order already covers the SKU, say so in a note and do not add a second buy.
If the fastest quote is unapproved, name it as blocked and give the fastest approved lead time instead.

Rows:
{{rows}}
