# Framework migration contract

Change only TargetFramework in the assigned class-library project from
netstandard2.0 to net8.0. Preserve source, public API, dependencies and tests
byte-for-byte. Dependency graph: OrderDomain -> RefundRules -> AuditTrail.
Migration order: AuditTrail -> RefundRules -> OrderDomain (consumers first).
Build and run the same 15 characterization cases before and after each task.

This runnable macOS/Linux fixture uses SDK-style netstandard2.0 libraries as a
.NET Framework-compatible starting point. It is NOT an actual net48 build or
a demonstration of migrating System.Web/WCF/Windows-only dependencies.
Real .NET Framework baselines require a Windows runner and their own assessment.
