# STORY-142: Partial refunds with an audit trail

## Business ask
Allow support to refund part of a paid order, with an actor and reason recorded.
Existing full refunds must continue to work.

## Clarification to ask live
Should repeated partial refunds be capped individually or cumulatively?
Answer: cumulatively at the original paid amount. Reject rather than round
amounts with nonzero fractional cents. Trailing decimal zeros are valid:
1.000m represents the same monetary value as 1m.

## Acceptance criteria
- AC1: A full refund still succeeds and creates one audit record.
- AC2: 30.25 + 69.75 against 100 succeeds; an additional .01 is rejected.
- AC3: Zero, negative, over-balance and fractional-cent amounts are rejected.
- AC4: Null orders or blank actor/reason are rejected before state changes.
- AC5: Every successful refund records order id, actor, reason and exact amount.
- AC6: Rejected refunds change neither balance nor audit count.

## Repository grounding
Read src/OrderDomain/Order.cs, src/RefundRules/RefundPolicy.cs and
src/AuditTrail/OrderService.cs before planning. These are already the completed
reference implementation. For a live T3 exercise use the isolated review fixture;
do not claim the completed reference needs implementing again.
The historical policy accepted only full refunds; see
fixtures/legacy/RefundPolicy.cs.txt. The spec changes that policy, not the
migration contract. Audit storage is in-memory for this training slice, not
a durable accounting ledger.
