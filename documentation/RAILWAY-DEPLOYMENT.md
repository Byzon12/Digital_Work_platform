# DWP Railway Staging Deployment

## Status

Repository-side deployment preparation is in progress. Railway account access is not connected to this session, so no Railway project, environment, service, variable, domain, volume, or deployment has been created or changed. Deployment URLs and account-specific cost estimates are therefore not available yet. The default Railway environment must remain untouched until the existing project and environments have been inspected.

This plan is for a closed-beta **staging** environment. Do not point staging at production data or enable live payments.

## Target architecture

```mermaid
flowchart LR
  WorkerEmployer[Worker and Employer web]
  Admin[Super Admin web]
  Mobile[Flutter mobile]
  API[Django REST API]
  DB[(Staging PostgreSQL)]
  Cache[(Staging Redis)]
  Files[(Private persistent task files)]
  WorkerEmployer -->|HTTPS| API
  Admin -->|HTTPS| API
  Mobile -->|HTTPS| API
  API --> DB
  API --> Cache
  API --> Files
```

Use one Railway project named `DWP` with isolated `staging` and `production` environments. The services described below belong only in `staging`; the existing production environment and its data must not be modified during this work.

| Railway service | Source root | Build/runtime |
| --- | --- | --- |
| `dwp-backend` | `/backend` | Dockerfile; Gunicorn WSGI; `/healthz`; run migrations as a pre-deploy step |
| `dwp-web` | `/web` | Static Website; `npm ci && npm run build`; output `dist`; `VITE_API_URL` set at build time |
| `dwp-admin` | `/admin-web` | Static Website; `npm ci && npm run build`; output `dist`; `VITE_API_URL` set at build time |
| `PostgreSQL` | Railway managed database | Private service reference, `DATABASE_URL`; managed data storage |
| `Redis` | Railway managed database | Private service reference, `REDIS_URL` |

The Worker and Employer experiences remain in the existing shared web client. The Super Admin client remains a separate web service. Flutter uses the same HTTPS API and has no tasking workspace route.

Railway's Website service serves Vite output from its CDN without a running container. The `public/_redirects` files preserve client-side routes on refresh, and `public/_headers` adds browser security headers. Railway's static Website feature currently has no compute or bandwidth charge; verify the account plan and limits before applying anything. [Railway Websites](https://docs.railway.com/websites)

## Service configuration

### Backend

- Root directory: `backend`
- Build: Dockerfile at `backend/Dockerfile`
- Start: Dockerfile command binds Gunicorn to Railway's `PORT`
- Pre-deploy command: `python manage.py migrate --noinput`
- Health path: `/healthz`; include Railway's `healthcheck.railway.app` hostname in `DJANGO_ALLOWED_HOSTS` so Railway's internal probe is accepted.
- Keep PostgreSQL and Redis private; the browser clients communicate only with the public HTTPS API domain.
- Non-debug Django now rejects a short/template `DJANGO_SECRET_KEY`, an empty `DJANGO_ALLOWED_HOSTS`, and a missing or loopback `REDIS_URL` at startup. This prevents a staging release from silently running with local-only configuration.
- The image runs Gunicorn as the unprivileged `dwp` account. Its entrypoint gives that account ownership of the configured private media mount before starting the server.
- `collectstatic` runs while building the image; WhiteNoise serves Django static assets.
- Do not add `runserver` or execute migrations in the normal start command.

### Worker and Employer web

- Root directory: `web`
- Build command: `npm ci && npm run build`
- Output directory: `dist`
- Fallback file: `index.html`
- Build variable: `VITE_API_URL=https://<staging-api-domain>/api/v1`

### Super Admin web

- Root directory: `admin-web`
- Build command: `npm ci && npm run build`
- Output directory: `dist`
- Fallback file: `index.html`
- Build variable: `VITE_API_URL=https://<staging-api-domain>/api/v1`
- Keep administrative access restricted to approved test accounts. Do not expose system operations endpoints or secrets in the static client.

### PostgreSQL and Redis

Use Railway's private service references from the staging API service:

```text
DATABASE_URL=${{PostgreSQL.DATABASE_URL}}
REDIS_URL=${{Redis.REDIS_URL}}
```

Reference syntax depends on the exact Railway service names. Confirm the generated references in the staging environment before deployment. Do not create public TCP proxies for either database. Django uses `DATABASE_URL` when present and keeps the existing `POSTGRES_*` variables for local Compose.

## Environment variables

Set variables in Railway's staging environment only. Add values individually; never upload the local `.env` file.

| Variable | Staging value or source | Secret? |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Unique generated random secret of at least 50 characters for staging | Yes |
| `DJANGO_DEBUG` | `0` | No |
| `DJANGO_ALLOWED_HOSTS` | Exact backend Railway hostname and `healthcheck.railway.app` | No |
| `DATABASE_URL` | Private PostgreSQL reference | Yes |
| `REDIS_URL` | Private Redis reference | Yes |
| `CORS_ALLOWED_ORIGINS` | Exact HTTPS worker/employer and admin origins, comma separated | No |
| `CSRF_TRUSTED_ORIGINS` | Same HTTPS frontend origins, comma separated | No |
| `DJANGO_DB_CONN_MAX_AGE` | `60` | No |
| `DJANGO_LOG_LEVEL` | `INFO` | No |
| `DJANGO_SECURE_SSL_REDIRECT` | `1` | No |
| `DJANGO_HSTS_SECONDS` | `3600` for staging | No |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS` | `0` | No |
| `DJANGO_HSTS_PRELOAD` | `0` | No |
| `DWP_PRIVATE_MEDIA_ROOT` | `/app/private_media` after approved persistent storage is mounted there | No |
| `DWP_PAYMENT_MODE` | `mock` | No |
| `DARAJA_ENVIRONMENT` | `sandbox` | No |
| `DARAJA_PUBLIC_BASE_URL` | Backend HTTPS URL; set before sandbox callback validation | No |
| `DARAJA_CALLBACK_TOKEN` | Random callback path token; keep secret | Yes |
| `DARAJA_CONSUMER_KEY`, `DARAJA_CONSUMER_SECRET`, `DARAJA_SHORTCODE`, `DARAJA_PASSKEY`, `DARAJA_B2C_SHORTCODE`, `DARAJA_INITIATOR_NAME`, `DARAJA_SECURITY_CREDENTIAL` | Leave unset while payment mode is `mock`; enter sandbox values only when authorized to validate the sandbox | Yes |
| `DARAJA_STK_TRANSACTION_TYPE`, `DARAJA_B2C_COMMAND_ID` | Keep the safe defaults from `.env.example` unless the sandbox setup requires a documented change | No |
| `DJANGO_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Configure only after the DWP email provider is selected | Some are secret |
| `DWP_ENABLE_API_THROTTLING` | Current application default remains `0`, consistent with the prior request to remove throttling during development. Review and tune before opening staging beyond a closed beta. | No |

Frontend `VITE_API_URL` is a **build-time** variable for each Railway Website service. Set it on both web services and redeploy after the API domain exists. Flutter is configured with `--dart-define DWP_API_URL=https://<staging-api-domain>/api/v1`; retain the current emulator default for local development.

## Files and database protection

Tasking attachments use Django `FileField` storage at `DWP_PRIVATE_MEDIA_ROOT`, and downloads are served by an authenticated assignment-scoped API view. They must not be exposed from a public static directory.

The current model does not use S3/object storage. Before accepting hosted uploads, attach a persistent Railway volume to `dwp-backend` at `/app/private_media`, or implement and validate a private S3-compatible storage backend. Volume attachment is a billable storage decision and must be checked against the account's plan and approved before provisioning. Until it is attached and verified, do not treat uploaded staging files as durable.

Railway's managed PostgreSQL service owns its persistent database storage; do not mount a second application volume over it. Before relying on automated backups, inspect the actual plan and set a schedule supported by the account. The available backup schedule depends on Railway plan and volume configuration. [Railway volume backups](https://docs.railway.com/volumes/backups)

### Backup and restoration procedure

1. Confirm the target is the staging PostgreSQL service and the operator has a secure shell session.
2. Create an encrypted custom-format `pg_dump` backup using the Railway private connection. Keep the dump outside Git, ticket comments, and shared logs.
3. Record the staging environment, capture time, and migration version alongside the encrypted backup.
4. Restore only into a newly created isolated staging database. Never use `--clean` against an existing environment and never restore staging data into production.
5. Run Django checks and a read-only smoke check against the restored database before directing staging clients to it.

## Migrations, CI and GitHub deployments

- A GitHub Actions workflow in `.github/workflows/ci.yml` runs the Django checks and test suite against PostgreSQL and Redis, builds both Vite clients, and runs Flutter analysis/tests.
- Link Railway to `Byzon12/Digital_Work_platform` and use `main` for staging only after the account and existing services have been inspected.
- Set service-specific root directories and watch paths (`backend/**`, `web/**`, and `admin-web/**`) so unrelated client changes do not redeploy every service.
- Enable GitHub autodeploy for staging and enable **Wait for CI**. Do not create or enable a production deploy trigger as part of staging setup.
- Run `python manage.py migrate --noinput` as a backend pre-deploy command. A failed migration must stop the deployment. Keep schema changes backward compatible with the currently running app.
- The local edits in this working tree are not committed or pushed. CI and GitHub autodeploy cannot see them until an approved push or merge occurs.

Railway's pre-deploy command runs between image build and application deployment and fails the release if the command exits unsuccessfully. [Railway pre-deploy commands](https://docs.railway.com/deployments/pre-deploy-command)

## HTTPS, domains and health

Railway-generated service domains provide HTTPS. After the backend domain is assigned, add that host to `DJANGO_ALLOWED_HOSTS`; add the two frontend origins to both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`. Django recognizes Railway's `X-Forwarded-Proto` header and redirects HTTP to HTTPS in non-debug mode. HSTS is limited to one hour in staging and does not include subdomains or preload.

`GET /healthz` returns only `{"status":"ok"}` and does not expose database credentials, topology or private health details. It is a liveness check, not proof that PostgreSQL, Redis, object storage, Daraja or application workflows are healthy. Those dependencies must be verified separately before closed-beta signoff.

## Payment safety

The staging setting must be `DWP_PAYMENT_MODE=mock`. The existing 25% DWP / 75% worker ledger split and escrow workflow remain in place, but staging must not initiate real money movement. Daraja callback configuration is prepared for later sandbox testing; do not switch to live credentials or `daraja` mode.

## Rollback

1. Stop staging promotion if CI, pre-deploy migration, or post-deploy workflow checks fail.
2. Use Railway's previous successful deployment for the affected staging service. Railway Website releases can be rolled back independently from API releases.
3. Do not reverse a migration automatically. Prefer a forward-compatible fix. Restore a backup only into an isolated database and only after confirming the target and consequences.
4. Recheck `/healthz`, login, and a small worker/employer mock-payment lifecycle before reopening the beta.

## Cost estimate

The exact cost cannot be calculated until the Railway plan, region, resource usage, data volume, and storage choices are inspected. Railway currently lists a $5/month Hobby plan with $5 included resource usage and a $20/month Pro plan with $20 included; RAM, CPU, egress, and volume storage above included usage are billed separately. Its published rates include $10/GB-month for RAM, $20/vCPU-month for CPU, $0.05/GB egress, and $0.15/GB-month for volume storage. Static Websites currently have no container compute or bandwidth charge. These are platform rates, not a DWP usage forecast. [Railway pricing plans](https://docs.railway.com/pricing/plans), [bill details](https://docs.railway.com/pricing/understanding-your-bill)

No plan upgrade, extra volume, or other potentially paid resource should be provisioned without checking the account's current plan and obtaining the requested approval.

## Known limitations and release gates

- Railway MCP/CLI account access is not connected to this session; service inventory, environment isolation, domains, references, billing, and deployment cannot yet be verified.
- Hosted task attachment durability is blocked until a persistent private volume or validated private object store is configured.
- SMTP delivery is not configured. Native mobile push delivery is not part of the current notification implementation.
- Celery is installed as a dependency but no deployed background worker has been identified; do not create one until actual scheduled/asynchronous tasks require it.
- `DWP_ENABLE_API_THROTTLING` remains off as requested during development. Tune and enable abuse controls before public launch.
- Daraja is mock-only until an explicitly authorized sandbox validation; live payments remain disabled.
- Full deployed end-to-end workflows, role checks, account isolation, staff payroll, mock settlements, and Flutter API connectivity must be exercised against staging after Railway access is available. Repository builds alone do not prove those workflows.
- Django's deployment check currently reports many non-fatal drf-spectacular schema warnings for APIViews and warns about staging intentionally not enabling HSTS subdomains/preload. Review the schema warnings and retain HSTS subdomain/preload disabled for Railway's shared generated domains; the runtime staging secret must be long and random.
- Production remains unconfigured and untouched. Before production, independently review secrets, backup restore evidence, auth/MFA policy, rate limits, email delivery, incident response, payment reconciliation, privacy/retention, observability, and release rollback.

## URLs and verification report

Fill these with actual Railway values only after the services are created and verified:

| Target | URL/status |
| --- | --- |
| Worker and Employer web | Pending Railway staging setup |
| Super Admin web | Pending Railway staging setup |
| Backend API | Pending Railway staging setup |
| Backend health | Pending Railway staging setup |
| PostgreSQL | Private staging reference; do not publish connection string |
| Redis | Private staging reference; do not publish connection string |
| Payment mode | `mock` in the repository template; verify in the deployed environment |

