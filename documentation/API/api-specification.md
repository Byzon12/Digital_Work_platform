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
- `POST /admin/auth/token/` requires active staff credentials and a password. Administrator MFA is temporarily disabled. Its administrator access token is valid for one hour; the regular worker and employer token lifetime is unchanged.
- `GET /categories/`, `GET|POST /listings/`, `GET|PATCH /listings/{id}/`, `POST /listings/{id}/fund/`, and `POST /listings/{id}/publish/` cover listing discovery, M-Pesa prefunding, and the funded admin-review queue. Successful funding callbacks move listings to `pending_review`; only Super Admin approval changes them to public `open` status.
- `GET|PATCH /me/` returns or updates the authenticated user's own profile and account preferences. `account_type` and `username` are read-only. Profile preferences include appearance, language, time zone, profile visibility, discoverability, and notification choices.
- `POST /account/password/` requires the current password and a validated matching new password. A successful password change revokes active refresh tokens so each device must sign in again.
- `GET /payment-mode/` reports whether funding is configured for mock simulation or live Daraja. In mock mode, funding, refunds and worker payouts write simulated ledger transactions only and never contact M-Pesa.
- `GET|POST /organizations/` and `GET /memberships/` cover organization creation and a user's memberships.
- `GET|POST /applications/`, `POST /applications/{id}/decision/`, and `GET|POST /assignments/` cover open applications and managed assignment.
- `GET|POST /submissions/`, `POST /assignments/{id}/review/`, and `GET /assignments/{id}/history/` cover submission, review, and status history.
- `POST /assignments/{id}/payment/` is retired and returns `410 Gone`; clients cannot manually mark payments as paid.
- `POST /assignments/{id}/review/` with `decision=approve` automatically starts a Daraja B2C payout. The API returns 75% worker and 25% DWP split details. The assignment is marked `paid` and balanced ledger transactions are written only after a successful provider callback.
- `/payments/daraja/callback/{token}/{kind}/` accepts token-protected STK funding, B2C result, and B2C timeout callbacks. Provider event keys make repeated callback delivery idempotent. Timeouts enter reconciliation-required state and are never silently retried.
- Listing funding and payout use KES whole-shilling amounts. The work budget is reserved in full before admin review; admin rejection initiates a full refund to the employer's funding number.
- `GET /wallet/` and `GET /ledger/` expose ledger-derived balances and history.
- `POST /client-telemetry/` accepts authenticated worker/employer web or mobile session heartbeats and privacy-minimal `error` / `crash` events. It stores session UUID, platform, app version, role, uptime, and a client-measured API round-trip latency sample; it does not store user IDs, messages, request bodies, tokens, or stack traces. Aggregate client health is available to authorized platform administrators from `/admin/system-health/` and `/admin/system-operations/`.
- Admin Portal access is server-authorized using the existing staff account and role groups. `/admin/me/` returns the effective `resource.action` grants for the authenticated administrator. The supported roles are Super Admin, Support Admin, Finance Admin, Security Admin, and System Administrator; absent grants are denied.
- Administrative module and operation endpoints enforce view, update, approve, and export grants in Django. `/admin/overview/?mode=analytics` uses the separate analytics grant, `/admin/system-health/?live=1` uses live-monitoring access, and `/admin/exports/{resource}/` requires both view and export access. Exported CSV cells are escaped against spreadsheet formula execution.
- `/admin/iam/accounts/`, `/admin/iam/accounts/{id}/role/`, `/admin/iam/role-changes/`, `/admin/iam/role-changes/{id}/decision/`, and `/admin/iam/permissions/` are Super Admin-only and require a recorded reason. Sensitive role changes retain their approval step; when more than one Super Admin is active, a different administrator must approve. A deployment with one active Super Admin permits a separate approval by that administrator so initial role setup cannot deadlock. Permission changes revoke affected administrator sessions. Administrator tokens carry a session version and are rejected after role, permission, password, or staff-status changes.
- `/admin/audit-logs/` returns immutable, hash-chained privileged events; `/admin/audit-logs/integrity/` verifies the chain. Audit mutations record a reason and are appended by the backend. Worker and employer tokens and application routes remain separate from the Admin Portal.

The API currently uses JWT for user operations, rate limits requests, and publishes an OpenAPI document at `/api/schema/`. Public developer credentials, per-client scopes, usage analytics, webhook integrations, and a deprecation policy still need implementation before describing this as a production developer platform.

