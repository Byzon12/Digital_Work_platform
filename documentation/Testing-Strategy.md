# Testing Strategy

- Unit tests cover domain rules, calculations, validation, and state transitions.
- API integration tests cover authentication, object/tenant permissions, pagination, and error behavior.
- Workflow tests cover listing through application/assignment, submission, review, and payment state.
- Financial tests verify ledger balancing, idempotency, duplicate webhook handling, and reconciliation cases.
- Security checks cover access control, upload validation, rate limiting, and secret handling.
- Acceptance tests use realistic worker, employer, reviewer, and administrator journeys.
- Use isolated test data and provider sandboxes; never use live payment credentials in tests.

Define coverage thresholds, supported browsers/devices, and performance targets once launch scope is agreed.

