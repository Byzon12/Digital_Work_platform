# Development Roadmap

## Current implementation checkpoint

The repo contains Django domain apps, React and Flutter clients, and a web-only Super Admin Portal. Employer posts now reserve the full KES budget through a Daraja STK request before moderation; admin approval is required before worker discovery. Employer acceptance creates a single worker assignment for the funded budget. Employer approval of submitted work starts the Daraja payout split, with the 25% DWP fee and 75% worker share recorded in separate immutable ledger transactions after provider confirmation. Admin rejection starts a full refund. Sandbox and production credentials, B2C enablement, and the public HTTPS callback URL still need to be configured in `.env` before provider calls can complete. Outstanding MVP work includes recovery/reconciliation tools for failed payouts/refunds, full task execution/file uploads, KYC/email verification, messaging, and broader operations support.

1. Product decisions confirmed; finish requirements, threat model, data model, public API contract, and web/mobile UX flows.
2. Build identity, profiles, organization membership, and authorization foundation.
3. Deliver marketplace listing creation, moderation, discovery, and filtering; phase category activation on the shared category model.
4. Implement applications/assignments, task execution, and lifecycle history.
5. Implement submissions, review, revisions, and disputes.
6. Complete Daraja sandbox and production provisioning, reconcile failed/unknown callbacks, and validate refunds and payout settlement with the launch account.
7. Add notifications, messaging, ratings, and operational administration as MVP scope requires.
8. Deliver web, mobile, and public API clients with consistent lifecycle behavior and documentation.
9. Validate the end-to-end lifecycle with users; expand category availability, internationalization, and automation according to demand.
10. Extract services only when operational or team needs justify the added complexity.

## Release gate

The first release is complete when a chosen work type can move through its full work lifecycle with authorization, audit history, operational support, and payment tracking appropriate to the launch market.

