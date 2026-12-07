# Migration assessment guide

This guide is source-backed preparation, not a claimed subagent transcript.
Live migration-assessor inspects the current disposable checkout and produces
reports/assessment.json; migration-planner consumes that report in a new context.

| Project | Evidence | Risk / gate |
| --- | --- | --- |
| OrderDomain | src/OrderDomain/Order.cs | Decimal balance invariant; preserve source and API |
| RefundRules | src/RefundRules/RefundPolicy.cs | Cumulative limit, null/precision checks; preserve source |
| AuditTrail | src/AuditTrail/OrderService.cs; staged RefundAuditCodec.cs | Legacy JSON serializer replacement; wire/decimal/error/API characterization |

Only prepare("migration") stages fixtures/migration/RefundAuditCodec.legacy.cs.txt
and MigrationCodecTests.cs.txt as compiled source and tests. The baseline gate
checks the legacy serializer before any migration; the same 31 cases gate every
checkpoint. The supplied modern codec is a deterministic rehearsal worker,
not evidence of an independent agent's migration work.

Migrate consumers first: AuditTrail -> RefundRules -> OrderDomain. A net8.0
consumer can reference netstandard2.0, preserving mixed-target builds.
M1 includes source remediation to System.Text.Json; M2/M3 need no source changes.
The planner must explain the assessed risk/mitigation and match the spec's
fixed task boundaries. Unexpected dependencies or coverage gaps block migration.

Inspect exact project diffs, protected source/test bytes, JSON field semantics,
historical payloads, escaping, decimal values and exception behavior. A green
build alone is not acceptance. Independent migration-reviewer can veto the
patch; scripts alone validate, retry and create local checkpoints.

This remains netstandard2.0 -> net8.0, not net48/System.Web/WCF migration.
Audit persistence, concurrency, idempotency and Windows-only compatibility
require their own assessment and are outside this slice.
