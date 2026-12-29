# On-site work

Apply Django migrations before starting the updated API. Install the locked Flutter dependencies and rebuild Android to include foreground location permissions. Browser location requires HTTPS or localhost.

Employers select on-site work and post from the workplace. Workers choose nearby work in the web marketplace or the Flutter worker dashboard. The server checks the 500 m radius when discovering work, applying, checking in and checking out. It trusts client coordinates. Restrict access to proxy logs and redact query strings containing location data.

Existing applications and assignments remain visible away from the site. Listings created before coordinates were stored require a verified location before they can be discovered or used for attendance. Funded terms are locked, so review legacy records before rollout.

The worker accepts the terms by checking in. Check-out must reference the current session ID. A worker may have one open session across all assignments. Only completed sessions contribute to recorded hours. Both clients refresh work records periodically. Use a manual refresh when switching devices if a change has not appeared yet.

The employer reviews the submitted summary with the existing quality classifications and percentage scores. Approval uses the existing settlement service. Hourly earnings use completed attendance up to the funded maximum. Fixed work uses the agreed per-worker amount.

Run `python manage.py test apps.work` from the backend. The cross-client API tests use separate authenticated clients and mock settlement. For device verification, post from each platform, approve the funded listing, apply from the other platform, then switch devices during an open session. Verify the same session, hours, submission, review and payment appear on both.
