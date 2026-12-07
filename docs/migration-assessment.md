# Pre-staged migration assessment

Prepared from source inspection, not a claimed subagent transcript.

| Project | Evidence | Risk / gate |
| --- | --- | --- |
| OrderDomain | src/OrderDomain/Order.cs | Decimal balance invariant; no dependencies |
| RefundRules | src/RefundRules/RefundPolicy.cs | Cumulative limit, null and precision checks |
| AuditTrail | src/AuditTrail/OrderService.cs | Validation before mutation; in-memory audit |

Dependency order is OrderDomain -> RefundRules -> AuditTrail. All start on
netstandard2.0; the net8.0 test host consumes them. Migrate consumers first:
AuditTrail, then RefundRules, then OrderDomain. This keeps mixed-target references
valid at every checkpoint without introducing multi-targeting. The same test file must remain
unchanged during migration. Migrate one target at a time. Compare exact source
and project diffs, not merely green tests. Audit persistence, concurrency,
idempotency and Windows-only APIs are outside this slice.
