# Digital Work Platform

Documentation-first foundation for a modular, API-first digital work marketplace. The product brief and initial architecture are in [`documentation/`](documentation/Project-Charter.md).

## Current status

The current implementation includes identity, organizations, web and mobile workspaces, marketplace discovery, funded listing moderation, applications, assignments, submissions, review, and a Daraja-backed escrow and payout flow with an immutable ledger. Live M-Pesa calls remain disabled until Daraja settings are added to the local environment. See the roadmap for what's next.

## Proposed stack

- Backend: Python and Django REST Framework
- Web: React and TypeScript
- Mobile: Flutter
- Data: PostgreSQL, Redis, and object storage
- Background work: Celery
- Packaging: Docker

See [`documentation/Development-Roadmap.md`](documentation/Development-Roadmap.md) for the planned sequence.

## Local development

Run `docker compose up --build` for local defaults. Copy `.env.example` to `.env` only if you want to override them. The API is served at `http://localhost:8000/api/v1/`; interactive API docs are at `http://localhost:8000/api/docs/`. The public/worker/employer web client is served at `http://localhost:5173/`, and the separate web-only Super Admin Portal is at `http://localhost:5174/`. See [the Super Admin Portal setup](documentation/Super-Admin-Portal.md) for staff provisioning and mandatory MFA. To use the Flutter app, run it from `mobile/` with `flutter run`; Android emulator API access defaults to `10.0.2.2:8000`. For a physical phone on the same Wi-Fi, set `DWP_API_URL` to the computer's LAN address, for example `flutter run --dart-define=DWP_API_URL=http://<PC_LAN_IP>:8000/api/v1`.

Create a local administrator after the containers are running with `docker compose exec backend python manage.py createsuperuser`, then follow the MFA enrollment steps in the Super Admin Portal guide. Staff administration is available only through the dedicated portal at `http://localhost:5174/`; the built-in Django admin route is disabled.

## M-Pesa funded work

Local development defaults to `DWP_PAYMENT_MODE=mock`: the employer funding step, admin approval queue, worker application and submission, employer review, 75%/25% ledger split, and refunds are simulated. Mock transactions are visibly marked and never contact Daraja or move money. Mock mode is accepted only while Django `DEBUG` is enabled. Set `DWP_PAYMENT_MODE=daraja` to use Daraja; real mode requires M-Pesa numbers and the configured callback credentials. In either mode, funded work goes to the Super Admin review queue and only approved work appears in worker discovery.

To connect a Daraja sandbox app, add the `DARAJA_*` settings from `.env.example` to your local `.env`, then restart the backend (`docker compose up -d backend`). Set `DARAJA_PUBLIC_BASE_URL` to a public HTTPS address that forwards to this backend; `localhost` cannot receive Safaricom callbacks. Use Daraja sandbox credentials, an enabled STK product, and a B2C sandbox shortcode/initiator/security credential. Keep secrets in `.env`, never in source control or chat. Production requires separately provisioned production credentials and a production-enabled Daraja account.
