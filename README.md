# Digital Work Platform

Documentation-first foundation for a modular, API-first digital work marketplace. The product brief and initial architecture are in [`documentation/`](documentation/Project-Charter.md).

## Current status

The product scope is confirmed: hybrid marketplace and managed assignments, all work categories introduced in phases, and web + mobile + public API at launch. The current implementation includes identity, organizations, marketplace discovery and publishing, work applications/assignments/submissions/review, plus an immutable ledger foundation. See the roadmap for what's next.

## Proposed stack

- Backend: Python and Django REST Framework
- Web: React and TypeScript
- Mobile: Flutter
- Data: PostgreSQL, Redis, and object storage
- Background work: Celery
- Packaging: Docker

See [`documentation/Development-Roadmap.md`](documentation/Development-Roadmap.md) for the planned sequence.

## Local development

Run `docker compose up --build` for local defaults. Copy `.env.example` to `.env` only if you want to override them. The API is served at `http://localhost:8000/api/v1/`; interactive API docs are at `http://localhost:8000/api/docs/`. The public/worker/employer web client is served at `http://localhost:5173/`, and the separate web-only Super Admin Portal is at `http://localhost:5174/`. See [the Super Admin Portal setup](documentation/Super-Admin-Portal.md) for staff provisioning and mandatory MFA. To use the Flutter app, run it from `mobile/` with `flutter run`; Android emulator API access defaults to `10.0.2.2:8000`.

Create a local administrator after the containers are running with `docker compose exec backend python manage.py createsuperuser`, then follow the MFA enrollment steps in the Super Admin Portal guide. Staff administration is available only through the dedicated portal at `http://localhost:5174/`; the built-in Django admin route is disabled.
