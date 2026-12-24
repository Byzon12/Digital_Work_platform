# Database Design (Initial)

## Identity and tenancy

- `User`: authentication identity and account state.
- `Profile`: public worker-facing details and preferences.
- `Organization`: employer or workforce tenant.
- `Membership`: user, organization, role/capability, status, and audit metadata.
- `Team` and `TeamMembership`: optional grouping within an organization.

## Work

- `Category`, `Skill`, `WorkListing`: discoverable work definition and terms.
- `Project`, `Milestone`, `Task`, `TaskRequirement`: execution structure.
- `Application` and `Proposal`: worker interest and terms.
- `Assignment` and `AssignmentEvent`: agreed work and append-only lifecycle history.
- `Submission`, `Attachment`, `Revision`, `Review`, `ReviewCriteria`: deliverables and quality review.

## Finance and trust

- `LedgerAccount` and immutable `LedgerEntry`: balanced, currency-specific money movement.
- `Payment`, `Withdrawal`, `ProviderEvent`: provider workflow and reconciliation references.
- `Dispute`, `Rating`, `Feedback`, `AuditLog`: governance and trust history.

## Design constraints

- Use UUID identifiers for externally referenced records where appropriate.
- Store money as integer minor units plus ISO currency code; never use floating point.
- Store timestamps in UTC and retain the relevant locale/time zone for display and scheduling.
- Add database constraints for unique memberships, valid state transitions where practical, and ledger balancing.
- Avoid storing raw payment credentials. Minimize and protect identity verification data.
- Define deletion, retention, and export behavior before collecting sensitive data.

The schema must support both application-based and direct managed assignments. Categories are data-driven so the planned work families can be introduced in phases without schema changes. Detailed constraints and migrations follow the approved domain workflows.

