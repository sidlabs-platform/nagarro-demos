# Assessed library migration contract

Migrate the synthetic netstandard2.0 libraries to net8.0 with assessment,
planning, bounded implementation and independent review. The disposable
migration fixture adds a legacy audit codec and its characterization suite
before any framework change. Other demos retain their original source/tests.

Dependency graph: OrderDomain -> RefundRules -> AuditTrail.
Migration order: AuditTrail -> RefundRules -> OrderDomain (consumers first).
Build and run the same 31 characterization cases before and after each task:
15 existing refund cases plus 16 migration codec cases. Tests cannot change.

## Approved tasks and write boundaries

| Task | Project | Allowed changes |
| --- | --- | --- |
| M1 | src/AuditTrail/AuditTrail.csproj | Exact target change; replace legacy serializer in src/AuditTrail/RefundAuditCodec.cs |
| M2 | src/RefundRules/RefundRules.csproj | Exact TargetFramework netstandard2.0 -> net8.0 only |
| M3 | src/OrderDomain/OrderDomain.csproj | Exact TargetFramework netstandard2.0 -> net8.0 only |

Project files must otherwise remain byte-for-byte unchanged: no new packages,
references or properties. All source except the assigned M1 codec, all tests,
fixtures, policies and instructions remain unchanged. Preserve public APIs.
Tests pin the codec's sealed class, parameterless constructor, Serialize(RefundAudit)
returning string and Deserialize(string) returning RefundAudit.

## Compatibility remediation

M1 removes DataContractJsonSerializer and uses framework-provided System.Text.Json,
not a new runtime dependency. Preserve OrderId, Actor, Reason and Amount field
names with string/string/string/decimal types. Wire compatibility is semantic,
not byte-identical ordering or escaping. Read historical payloads and ignore
unknown fields. Preserve exact decimal values, including trailing zeros by value
and sub-cent values in the codec (refund validation remains in domain/rules).
Null method arguments throw ArgumentNullException with audit/json parameter
names. Invalid/incomplete payloads and duplicate known audit fields throw
FormatException. Do not silently
default missing fields, convert money to double, round, or change refund rules.

## Handoff and acceptance

The trusted runner runs the baseline gate, calls migration-assessor, validates
its JSON evidence, then calls migration-planner with that report. The plan must
match the fixed manifest (M1/M2/M3 and exact writable paths) above.
Each fresh migrator context receives one task and assessment/plan evidence.
After an allowed-diff check and successful build/tests, the runner exports the
patch and calls read-only migration-reviewer with the patch and reports.
Invalid reports, blocked stages, unresolved findings, scope drift or failed
tests cannot tick tasks or create checkpoints. Review rejection starts a fresh,
bounded attempt; out-of-scope work requires human re-planning.
Only the runner persists reports, ticks tasks and creates local commits.
At most three attempts per task, 300 seconds per stage call; build/test gates
each retain a 180-second timeout. The human owns final review and merges.

Rehearsal copies the supplied modern codec and writes explicitly labeled
deterministic reports. It runs real build/test/diff gates but is not evidence
of independent assessment, planning or model review.

This runnable fixture uses SDK-style netstandard2.0 libraries as a
.NET Framework-compatible starting point. It is NOT an actual net48 build or
a demonstration of migrating System.Web/WCF/Windows-only dependencies.
Real .NET Framework baselines require a Windows runner and their own assessment.
