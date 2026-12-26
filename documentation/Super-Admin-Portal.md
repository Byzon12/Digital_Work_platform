# Super Admin Portal

The Super Admin Portal is a separate web application at `http://localhost:5174/`. It has no link or session sharing with worker or employer portals. It uses the dedicated `/api/v1/admin/` API and requires an active Django staff account, its password, and a six-digit TOTP code. There is no public admin registration.

## Local setup

1. Configure a long random `ADMIN_MFA_MASTER_KEY` in the local `.env` file. Keep it separate from `DJANGO_SECRET_KEY`, do not commit it, and back it up securely. `.env.example` shows the variable name only.
2. Start the platform with `docker compose up --build -d`.
3. Provision an administrator through Django's internal command if one does not already exist: `docker compose exec backend python manage.py createsuperuser`.
4. Enroll the staff account in an authenticator app: `docker compose exec backend python manage.py provision_admin_mfa <username>`. Add the printed TOTP secret or provisioning URI to the authenticator. The URI contains a reusable credential; treat it as a password and do not share it.
5. Open `http://localhost:5174/` and sign in with the admin email/username, password and current authenticator code.

Admin access tokens are limited to 15 minutes and stored in session storage. A new login requires a current MFA code. Staff access and every protected API request are checked server-side. Admin login and administrative state changes create append-only audit events.

## Available modules

- Dashboard and Analytics: live database counts, registration/listing activity for 30 days, platform-fee ledger totals and attention counts.
- Workers: search, suspend and reactivate worker accounts with a required reason.
- Employers: inspect organizations and record verification decisions with a required reason.
- Jobs & projects: inspect listings and pause, reopen or close them with a required reason.
- Tasks and Quality assurance: inspect assignment status, including submitted and disputed work.
- Transactions and Revenue: read-only ledger entries; no balance editing is exposed.
- System health and Live monitoring: database, backend and Redis checks, plus first-party worker/employer web and mobile telemetry for active sessions, app versions, session uptime, API latency samples, client errors and crash reports.
- Client telemetry uses authenticated session heartbeats and records no user IDs, device IDs, request bodies, access tokens, stack traces or raw error messages. Super Admin and system/security administrators can view aggregate telemetry in the operations and system-health pages.
- Audit logs: administrative logins and interventions.

Withdrawals, disputes, announcements, security configuration and platform settings are shown as unavailable workflows because their underlying business models and approval flows are not yet present. Destructive financial controls are intentionally not exposed.

## TOTP enrollment key

Each administrator's TOTP secret is derived from the master key and normalized username. Losing the master key invalidates all enrolled codes. Rotating it requires re-enrolling each administrator. Provisioning output must be delivered only to the account owner over an approved secure channel.
