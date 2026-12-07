# Grounded implementation plan

Use decimal and existing class boundaries. No new runtime dependencies.
Order validates its invariant; RefundPolicy evaluates remaining balance;
OrderService validates audit identity before changing order or audit.
Keep the historical full-refund test green. Characterize edge cases before
changing code. Review the public API and rejection semantics afterward.

This reference feature is complete; Demo 2 stages the missing-null-guard task
in a fresh disposable checkout. Framework migration is a separate plan.
