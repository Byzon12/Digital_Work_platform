# DWP integration and release audit

This report covers the local checkout and Docker database. Production readiness remains unverified. No live money moved during testing.

## Findings and changes

| Finding | Implemented change | Remaining consideration |
|---|---|---|
| Web section state and Flutter startup defaults lost the destination | Browser history with account-scoped restoration, permission checks and mobile preferences after authentication | Test production deep links after deployment |
| Nearby listing responses included precise coordinates | Django removes private fields from worker listing responses. Workers see public area and an upper distance band rounded to 100 m within the existing 500 m boundary. Assigned workers receive exact details through assignment terms during active and revision work | Employers must keep addresses out of public titles, descriptions, instructions in public free text and area names. Distance bands and repeated queries can still reveal approximate location |
| Posting assumed the employer was at the site | Site picker accepts device GPS or Places text search, pin adjustment, reverse lookup, address, building and instructions. Both clients submit explicit confirmation. Django requires confirmation on creation or location edits | Update clients together. Older builds cannot post a new onsite listing without confirmation |
| Production web policy disabled geolocation | Marketplace permits same-origin geolocation and required Google script and font sources | HTTPS is needed outside localhost. Verify CDN headers on the deployed origin |
| No distinction between arrival and paid attendance | Optional en route and arrived updates, server geofence, notifications and arrival timestamps. Starting work rechecks position and funding. Direct check-in also records arrival. The existing attendance table remains authoritative | A client location is a claim. Low accuracy requires a new fix. No administrator override or anti-spoofing assurance is provided |
| No per-worker task visibility | Separate worker preferences and hidden/restored relations, owner and approved-status validation, seven views on both clients | Global hide applies to future completions. Restoring a task creates an exception until the global setting changes. Individual hides survive disabling global hide. Existing assignment pagination still applies |
| Messages screens had static empty states | Assignment threads with notification events and authorized reads and writes. Web polls an open conversation. Mobile offers explicit refresh | Latest 100 messages per conversation. No attachments, older history UI, abuse moderation or read receipts |
| Discord verification requested | Source search found no Discord account linking or role sync in backend or clients | Cannot verify a missing integration |
| Admin disputes | Existing disputed task states and review screens identified | Admin Disputes now reads the latest 100 disputed assignments using disputes.view. Evidence submission, appeals and resolution are still missing. Withdrawals and announcements require separate follow-up |

The filter for pending tasks uses active assignments awaiting consent. Submitted and disputed work appears under review. Approved work counts as completed regardless of settlement. Cancelled, rejected and returned assignments share the cancelled view. Visibility never removes assignments, reviews or financial entries and does not filter employer or administrator reporting.

## API and schema

All paths are beneath `/api/v1/`. The backend resolves destination coordinates from the caller's assignment. The location helpers for point validation, distance, geocoding, route calculation, map display and device location are shared across use cases. The current route authorization adapter accepts assignments only. Future services need their own ownership checks.

| Method and path | Access and effect |
|---|---|
| GET and POST `assignments/visibility/` | Workers only. Submit either `{"hide_completed":true}` or `{"assignment":123,"hidden":true}` |
| GET and POST `assignments/{id}/messages/` | Assigned worker or active owner or manager. Body is limited to 2,000 characters |
| POST `locations/search/` and `locations/reverse/` | Employers only. Query text or coordinates |
| POST `locations/route/` | Active or revision onsite worker only. Submit assignment ID, current coordinates and travel mode |
| POST `assignments/{id}/attendance/` | Adds travel and arrive actions. Arrival and check-in require accuracy in metres. Checkout preserves existing session ID verification |
| Listing create and update | New site_confirmed write-only flag, address, building and instructions. Public location remains the general area |
| GET `admin/disputes/` | Authenticated platform administrators with disputes.view only |
| Assignment read | travel_state, arrived_at and protected site snapshot. Existing settlement and submission endpoints unchanged |

Migrations are `marketplace.0008_worklisting_address_worklisting_building_and_more`, `work.0012_assignment_arrived_at_assignment_travel_state_and_more` and `work.0013_assignmentmessage`. Run `python manage.py migrate --noinput` before serving the new API. Existing worksite snapshots do not gain newly entered addresses retroactively.

## Deployment and external dependencies

- Set `GOOGLE_MAPS_SERVER_KEY` in the Django service only. Restrict to Places API (New), Geocoding API v4 and Routes API, and authorized backend egress IPs. Never put the server key in client bundles.
- Set `VITE_GOOGLE_MAPS_KEY` at marketplace build time. Allow only approved website referrers and Maps JavaScript API. Retain `VITE_API_URL`. Verify both SPA entry points with `node tests/navigation-deployment.mjs <marketplace-origin> <admin-origin>`.
- Set `DWP_MAPS_ANDROID_KEY` for Gradle and pass `--dart-define=DWP_MAPS_ENABLED=true` only when the Android key is configured. Restrict to Maps SDK for Android and the installed package and signing certificate. Keep separate credentials for debug and release. Without map configuration, clients offer external Google Maps and GPS. The checkout lacks an iOS runner. Native iOS packaging, bundle restrictions, SDK initialization, location usage text and device checks remain outstanding.
- Optional `DWP_ARRIVAL_RADIUS_M` defaults to 100 and is bounded to 1 through 500. Set an integer. The discovery and checkout boundary remains 500 metres.
- Routing is user initiated. Both clients request up to five routes per refresh and switch among returned options. A failed request is omitted, so a missing mode can also mean provider failure. Before assignment the walking estimate uses 75 metres per minute and the straight-line band. It is not a road route. No continuous tracking is added.
- Enable Google billing, per-API quotas, budget alerts and monitoring before rollout. The API has a 20 request per minute per-user location throttle and a 30 request per minute message throttle. These are not project billing caps. Confirm a shared cache in production. Review privacy, coordinate retention in access logs, provider attribution and data storage terms before launch.
- See [Google Maps API security](https://developers.google.com/maps/api-security-best-practices), [Routes](https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes), [reverse geocoding](https://developers.google.com/maps/documentation/geocoding/reverse-geocoding) and [Maps URLs](https://developers.google.com/maps/documentation/urls/get-started).

## Local verification results

| Check | Result |
|---|---|
| Django application suite | Django reported 53 tests OK in 1,171 seconds. The PowerShell output-filtering wrapper exited 1. The suite started before the last messaging and dispute edits |
| Final focused Django run | Two cross-platform lifecycle tests passed with exit code 0. Covers visibility, mocked route access, worker and employer messaging, administrator and worker dispute permissions, nearby boundaries, arrival, session duplication and payment retention |
| Mobile | Ten Flutter tests passed on a fresh temporary copy because OneDrive locked generated build assets. Includes posting, location permission retry, app restart, session expiry and mocked travel mode availability |
| Browser | Six Chrome navigation cases passed. A later targeted run passed four cases including the new hidden-task and assignment conversation checks. Cases overlap. The browser uses simulated API responses |
| Builds and configuration | Vite production builds passed for both portals. Local Compose configuration validated and three migrations applied. Five local SPA deep-link checks passed. Git diff whitespace check passed |

Run `python manage.py test apps --noinput` in the backend test environment, `flutter test` in mobile, then build both Vite clients with the API URL set and run `node --test tests/navigation.test.cjs` from the repository root. Chrome must be installed or supplied through CHROME_BIN.

## Verification boundaries

The Google provider is mocked in automated tests. No production Google keys, Cloud quota administration, real route, native device navigation, iOS build, live payments, Discord guild or Railway deployment were verified. The connected Railway workspace exposed no projects. Existing wallet, ledger, notification, submission, review and administration code was retained. This was not an exhaustive manual test of every control, security assessment, accessibility audit, international address validation, load test or production reconciliation exercise.
