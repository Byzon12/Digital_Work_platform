# Security and Privacy Specification

## Identity and access

- Use secure password hashing and short-lived access tokens with refresh-token rotation and revocation.
- Administrator MFA is temporarily disabled; administrator sign-in uses the account password. Worker and employer authentication flows remain independent.
- Enforce role-based and object-level authorization on the server for every read and write.
- Apply rate limits and abuse controls to authentication, listings, messaging, and payment endpoints.

## Data protection

- Require HTTPS in deployed environments and encrypt sensitive data at rest where appropriate.
- Store secrets outside source control and rotate provider credentials.
- Validate file type, size, ownership, and access; scan uploads before distribution.
- Minimize personal and KYC data, restrict access, and define retention and export processes.

## Payments and audit

- Verify provider webhook signatures and process events idempotently.
- Keep immutable financial entries and privileged-operation audit logs.
- Reconcile internal records with provider reports; document refund and dispute handling.
- Enable payment/escrow workflows only where provider and legal requirements permit.

## Reliability and response

- Maintain encrypted backups and document recovery objectives and restore procedures.
- Monitor authentication anomalies, permission failures, payment operations, and service health.
- Define incident ownership, escalation, and evidence-preservation procedures before production.

