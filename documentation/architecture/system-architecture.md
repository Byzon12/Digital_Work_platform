# System Architecture

## Proposed baseline

Use a modular monolith: one Django REST Framework backend, organized by business domain, with a shared versioned API for web, mobile, and public developer consumers. Public API clients require scoped credentials, published contracts, and rate limits.

```mermaid
flowchart LR
  Web[Web client] --> API[Versioned backend API]
  Mobile[Mobile clients] --> API
  API --> Domains[Domain modules]
  Domains --> PG[(PostgreSQL)]
  Domains --> Redis[(Redis)]
  Domains --> Files[Object storage]
  Domains --> Providers[Payment and messaging providers]
  Redis --> Jobs[Background workers]
```

## Domain modules

Accounts, organizations, profiles, marketplace, projects, tasks, applications, assignments, submissions, quality control, payments/ledger, messaging, notifications, reviews, disputes, analytics, and audit logs. Modules own their business rules and expose service-level operations; views remain thin.

## Core rules

- One identity may carry multiple capabilities; authorization is contextual to the organization and object.
- Organization-scoped records include an owning organization and enforce tenant isolation in query and mutation paths.
- Lifecycle transitions are explicit and audited.
- Financial records are append-only; corrections use compensating entries.
- Provider integrations use idempotency keys and verified webhooks.
- Background work is retry-safe and observable.

## Deployment shape

Containerized API and worker processes, managed PostgreSQL, Redis, and object storage. Separate development, staging, and production configuration. Secrets come from deployment secret storage, not source control. Service extraction is considered only when scaling or ownership needs justify it.

