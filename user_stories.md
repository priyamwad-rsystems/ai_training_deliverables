# User stories

Standing in for the planner, using only `inventory.db`. These are the ten questions to ask every week and the three actions that stay with a person. A real planner or buyer still needs to confirm the list. No colleague was interviewed.

## Ten questions

1. **Which SKUs are below the reorder point, and what is the shortfall?**
   As a planner, I want that list at the start of the week, so that I spend the week on shortages and leave healthy stock alone.
   Gasket at WH-EAST is the top of the current list: on hand 0, reorder point 120.

2. **Which of those shortages already have an open purchase order?**
   As a planner, I want inbound quantity next to the shortfall, so that I do not buy the same part twice.
   PO-5001, due 22 December, already includes Gasket, Hex Bolt, Cotter Pin, and O-Ring. PO-5002, due 30 December, includes Copper Wire and Hinge.

3. **What is on hand, allocated, and available for SKUs on open sales orders?**
   As a planner, I want available stock, so that I do not promise units that are already tagged to another order.
   Hex Bolt shows 40 on hand. 25 are allocated to SO-2401, so available is 15.

4. **Which orders are open, partial, or backordered, and when is the promise date?**
   As a planner, I want the open-order board, so that I can see a miss coming before the promise date.
   SO-2402 is partial. SO-2404 is backordered. Those promises fall on 18–22 December, so they are not late on 14 December.

5. **What was unit fill rate last month?**
   As a planner, I want units shipped ÷ units ordered for the closed month, so that I can tell a real service failure from an order that has not shipped yet.
   November was 162 / 162.

6. **What was OTIF last month?**
   As a planner, I want the share of orders that arrived on time and in full, so that early-and-complete is the bar, not "we shipped something."
   SO-2390 and SO-2395 both arrived one day early and complete. November OTIF was 2 / 2.

7. **For each shortage, who is the fastest approved supplier, and is the MOQ larger than the need?**
   As a buyer, I want lead time, MOQ, and price for approved suppliers only, so that a short lead time does not hide a minimum buy we cannot use.
   Gasket's approved source is Pacific Seals, 6 days, MOQ 100. The calculated reorder point is 10.

8. **Is a faster quote sitting on an unapproved supplier?**
   As a buyer, I want that quote visible and blocked, so that speed is not mistaken for permission.
   Unverified Parts Co offers Gasket in 3 days. `approved` is 0 and reliability is 0.41.

9. **How many days of supply do we have on the SKUs we might promise this week?**
   As a planner, I want days of supply on available stock, so that a large on-hand number does not hide units already allocated.
   Cotter Pin is 67.2 days on hand and 11.2 days on available. O-Ring is 208.6 days on hand at the recent rate, and it is still one unit under its stored reorder point of 150.

10. **What is waiting for approval, and does it duplicate an open PO?**
    As a planner, I want the pending-action queue beside open purchase orders, so that an agent draft cannot slip out as a second buy.
    PA-001 proposes 500 more gaskets from Apex. PO-5001 already has 500 gaskets from Apex.

## Three actions that always need a human

1. **Send a purchase order.**
   Software may draft the lines and write a `pending_actions` row. A person sets `approved_by` before anything is sent to a supplier.
   Rule: PA-001 stays pending while PO-5001 already covers those gaskets. A draft is not a buy.

2. **Place a buy with a supplier whose `approved` flag is 0.**
   Software may show the quote. It may not select that supplier, even when the lead time is shorter.
   Rule: Unverified Parts Co stays off the gasket buy. Three days does not clear `approved = 0`.

3. **Change `reorder_point`, `safety_stock`, or a customer's `promised_date`.**
   Software may show a calculated reorder point next to the stored one. A person decides which number buyers use, and a person is the only one who moves a promise date.
   Rule: do not replace Gasket's stored reorder point of 120 with the calculated 10. That 10 is one order spread over 56 days. Do not move SO-2404's promise date to make OTIF look better.
