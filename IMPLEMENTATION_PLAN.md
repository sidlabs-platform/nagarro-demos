# Bounded migration tasks

- [ ] M1 src/AuditTrail/AuditTrail.csproj
- [ ] M2 src/RefundRules/RefundRules.csproj
- [ ] M3 src/OrderDomain/OrderDomain.csproj

Accept only an exact netstandard2.0 -> net8.0 target change. Source, tests and
public APIs cannot change. The runner, not the model, ticks a task and commits
after the build and characterization gate passes. Default: one task per run;
three attempts per task, 300 seconds per agent call.
Migrate consumers first: a net8.0 consumer can reference netstandard2.0;
a netstandard2.0 consumer cannot reference a net8.0 dependency.
