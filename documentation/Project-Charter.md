# Digital Work Platform — Project Charter

## Vision

Build a trusted digital work infrastructure that connects employers with individuals and teams, and supports discovery, execution, quality review, payment, and reputation through one API-first platform.

## Product principles

- Start as a modular monolith with clear business-domain boundaries.
- Let one account act as a worker and employer, subject to authorization and verification.
- Enforce tenant and object access in the backend.
- Record money movement as immutable ledger entries.
- Design for Kenya and international use, including currencies, time zones, and country-specific requirements.
- Ship one complete work lifecycle before expanding into advanced capabilities.

## Confirmed product decisions

- Worker access: hybrid open marketplace and managed assignments.
- Work categories: all listed categories, introduced in phases with a consistent listing model.
- Launch surface: web, Android/iOS mobile, and a public developer API.

## MVP outcome

Deliver usable worker and employer experiences across web and mobile, a documented public API, and a complete path from listing through application or managed assignment, submission, review, and payment tracking, with administrative oversight. Categories will be enabled in phases.

## Out of scope for the first release

Advanced AI matching, complex enterprise workforce management, broad microservice decomposition, and sophisticated reputation automation. Payment handling must use compliant providers and workflows appropriate to each market.

## Success measures

- Workers can discover eligible work and understand its terms.
- Employers can publish work and complete a review cycle.
- Every assignment has a traceable status and history.
- Financial activity is reconcilable and auditable.
- Backend authorization prevents cross-user and cross-organization access.

