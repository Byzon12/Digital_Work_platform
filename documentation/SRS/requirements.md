# Software Requirements Specification (Initial)

## Status

Draft foundation. Product choices are confirmed in the Project Charter; detailed acceptance criteria remain to be agreed.

## Actors

- User: may hold worker and employer capabilities under one account.
- Organization member: acts for an organization according to membership permissions.
- Reviewer: evaluates submitted work where authorized.
- Administrator: manages platform operations and moderation.
- Financial administrator: reviews financial operations and reconciliation.

## Functional requirements

### Identity and organizations

- Users can register, authenticate, recover access, and manage profiles.
- The system supports email and phone verification, secure sessions, and role-based access.
- Users can create or join organizations; organization data is isolated by tenant permissions.
- Verification status and required checks are recorded without exposing sensitive data unnecessarily.

### Marketplace and work lifecycle

- Employers can create and manage listings with instructions, skills, compensation, eligibility, location, and deadlines.
- Workers can discover eligible opportunities and submit applications where the selected access model requires them.
- Employers can also assign work directly to selected individuals or teams for managed-workforce flows.
- The platform supports the planned work category families through extensible category and requirement configuration, with staged activation.
- Employers can review applications and make assignments.
- Workers can track assigned work, submit deliverables, and respond to revision requests.
- Authorized reviewers can approve, reject, or request revisions with an audit trail.
- Assignments support cancellation and dispute states.

### Finance

- The system records deposits, charges, fees, releases, refunds, and withdrawals as immutable ledger transactions.
- Payment provider callbacks are authenticated and idempotently processed.
- Payment release follows the agreed review and dispute rules and provider/regulatory constraints.
- Users can view transaction history and relevant balances derived from ledger entries.

### Communication and governance

- The system provides in-platform notifications for important lifecycle events.
- Administrative users can moderate listings, manage users and organizations, review disputes, monitor transactions, and access audit history.

## Non-functional requirements

- API-first backend serves web, mobile, and public developer API consumers with versioned endpoints.
- Public API access includes published documentation, scoped credentials, rate limits, and a versioning/deprecation policy.
- Modular monolith boundaries allow later extraction based on demonstrated need.
- PostgreSQL is the source of truth; Redis supports cache and background work.
- Files use object storage and validated upload flows.
- Sensitive operations are authorized server-side and logged.
- Services expose health, error, and operational metrics; backups and recovery are planned.
- Internationalization includes currency, locale, and time zone awareness.

## Acceptance criteria

Acceptance scenarios and measurable availability, performance, and retention targets must be agreed before release planning. Each implemented domain must have documented API behavior and automated unit/integration coverage as part of the project delivery process.

