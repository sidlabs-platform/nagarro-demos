# Bounded migration tasks

- [ ] M1 src/AuditTrail/AuditTrail.csproj
- [ ] M2 src/RefundRules/RefundRules.csproj
- [ ] M3 src/OrderDomain/OrderDomain.csproj

First hand off source-backed assessment to migration-planner. Read their reports
before implementation. M1 retargets AuditTrail AND migrates its staged audit codec
from DataContractJsonSerializer to System.Text.Json. Preserve codec APIs and the
wire/decimal/error contract in specs/migration.md. M2/M3 require only exact target
changes after dependency assessment. No other source, dependencies or tests change.

The runner, not the model, ticks a task and commits after allowed-diff checks,
build, all 31 characterization cases and independent migration review pass.
Default: one task per run; three attempts per task, 300 seconds per stage call.
Migrate consumers first: a net8.0 consumer can reference netstandard2.0;
a netstandard2.0 consumer cannot reference a net8.0 dependency.
