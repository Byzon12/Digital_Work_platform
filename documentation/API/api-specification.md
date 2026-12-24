# API Specification (Initial)

Base path: `/api/v1/`. Use JSON request/response bodies, standard HTTP status codes, pagination for collections, and a consistent error envelope with a stable code and human-readable message.

## Resource groups

- `/auth/`: registration, login, refresh, logout, verification, recovery.
- `/me/`, `/organizations/`, `/memberships/`: identity and tenant context.
- `/categories/`, `/skills/`, `/listings/`: marketplace discovery and publishing.
- `/projects/`, `/tasks/`, `/applications/`, `/assignments/`: work execution.
- `/submissions/`, `/reviews/`: deliverables and quality review.
- `/ledger/`, `/payments/`, `/withdrawals/`: financial views and requests.
- `/notifications/`, `/disputes/`, `/admin/`: communication and governance.

## API rules

- Enforce authentication, role, tenant, and object permissions on every protected operation.
- Use idempotency keys for payment-related writes and webhook processing.
- Version breaking changes; publish an OpenAPI document before implementation is considered complete.
- Never return secrets or unnecessary sensitive identity/payment details.
- Audit privileged mutations and lifecycle transitions.

Publish an OpenAPI contract and developer onboarding guide for the public API. Provide scoped client credentials, rate limits, usage visibility, and a version deprecation policy. Exact schemas, endpoint methods, and state transitions follow the approved MVP scope.

## Implemented starter routes

- `POST /auth/register/` creates an account. Password validation uses Django validators.
- `POST /auth/token/` accepts a username or email and password; `POST /auth/token/refresh/` rotates the refresh token; `POST /auth/token/blacklist/` revokes a refresh token.
- `GET /categories/`, `GET|POST /listings/`, `GET|PATCH /listings/{id}/`, and `POST /listings/{id}/publish/` cover listing discovery and publishing.
- `GET|POST /organizations/` and `GET /memberships/` cover organization creation and a user's memberships.
- `GET|POST /applications/`, `POST /applications/{id}/decision/`, and `GET|POST /assignments/` cover open applications and managed assignment.
- `GET|POST /submissions/`, `POST /assignments/{id}/review/`, and `GET /assignments/{id}/history/` cover submission, review, and status history.
- `GET /wallet/` and `GET /ledger/` expose ledger-derived balances and history.

The API currently uses JWT for user operations, rate limits requests, and publishes an OpenAPI document at `/api/schema/`. Public developer credentials, per-client scopes, usage analytics, webhook integrations, and a deprecation policy still need implementation before describing this as a production developer platform.

