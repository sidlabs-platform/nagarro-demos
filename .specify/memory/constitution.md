# Delivery lab constitution

1. Use C# decimal for money; currency supports cents. Reject, never round,
   fractional-cent amounts. Trailing zeros (1.000m == 1m) are valid and do not
   change the monetary value. No runtime dependencies in the three class libraries.
2. Preserve existing full-refund behavior and all public APIs during migration.
3. Characterization tests must pass before and after a framework change.
4. Refunds must be positive, within the remaining paid balance, and auditable.
   Reject null orders, empty audit identifiers, and fractional-cent amounts.
5. Use synthetic data only. Never read secrets, push, or merge in an agent run.
6. Assess and plan before migration; one approved project per fresh implementation
   context, followed by independent read-only review. Maximum three attempts per
   task, five minutes per stage call. M1 may remediate only the staged audit codec;
   all other source and tests are immutable. A deterministic gate owns task
   completion and commits.
7. Review spec/plan/tasks before implementation. A human reviews the final diff.
