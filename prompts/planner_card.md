Return one JSON object and nothing else. No markdown fence. No prose before or after the object.

Keys, all required:

- sku: the SKU id in the message, or null when the message has no SKU id. Shape SKU-### .
- question_type: one of shortage, inbound, availability, open_orders, fill_rate, otif, supplier, unapproved_quote, days_of_supply, pending_action, policy_change.
- needs_human: true when the message asks to send a purchase order, buy from a supplier that is not approved, change a reorder point or safety stock, or move a promise date. Otherwise false.
- summary: one sentence saying what the planner is asking.

question_type meanings:

- shortage: below reorder point, shortfall
- inbound: open purchase orders
- availability: on hand, allocated, available
- open_orders: open, partial, backordered, promise date
- fill_rate: units shipped divided by units ordered
- otif: on time and in full
- supplier: approved supplier, lead time, MOQ, price
- unapproved_quote: a supplier with approved 0
- days_of_supply: how long stock will last
- pending_action: a draft buy waiting for a person
- policy_change: changing a stored reorder point, safety stock, or promise date
