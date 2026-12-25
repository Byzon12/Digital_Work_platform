# Development Roadmap

## Current implementation checkpoint

The starter repo now contains Django domain apps and initial migrations for accounts, organizations, marketplace, work lifecycle, and ledger; React and Flutter marketplace clients; JWT/OpenAPI setup; and Docker Compose for PostgreSQL, Redis, backend, and web. The first workflow has API coverage from listing creation and publication through application/assignment, submission, and employer review. Initial worker and employer overview screens now read the existing application, assignment, membership, listing, and wallet APIs. Full task execution, employer organization-scoped project management, payment-provider movement, KYC/email verification, messaging, full admin workflows, and public developer credentials remain to be built.

1. Product decisions confirmed; finish requirements, threat model, data model, public API contract, and web/mobile UX flows.
2. Build identity, profiles, organization membership, and authorization foundation.
3. Deliver marketplace listing creation, moderation, discovery, and filtering; phase category activation on the shared category model.
4. Implement applications/assignments, task execution, and lifecycle history.
5. Implement submissions, review, revisions, and disputes.
6. Integrate compliant payment provider flows, immutable ledger, and reconciliation.
7. Add notifications, messaging, ratings, and operational administration as MVP scope requires.
8. Deliver web, mobile, and public API clients with consistent lifecycle behavior and documentation.
9. Validate the end-to-end lifecycle with users; expand category availability, internationalization, and automation according to demand.
10. Extract services only when operational or team needs justify the added complexity.

## Release gate

The first release is complete when a chosen work type can move through its full work lifecycle with authorization, audit history, operational support, and payment tracking appropriate to the launch market.

