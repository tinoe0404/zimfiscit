# Build status

Last reviewed: 14 December 2026

This is the living snapshot of what is built and what remains for the fiscal
gateway MVP. The [end-to-end implementation plan](./END_TO_END_IMPLEMENTATION_PLAN.md)
contains the full requirements, design constraints, and exit gates. For exact
setup commands and the smoke-test checklist, see [HANDOFF.md](./HANDOFF.md).

## Current state

The repository contains an authenticated dashboard with live read-only API
integration and an explicitly labeled local demo mode, plus a backend prototype
with scoped read APIs, queue-only receipt intake, and stored-condition alert
reconciliation. It is **not production-ready**. Receipt signing, QR derivation,
live FDMS submission, and complete fiscal-day operations remain unverified or
unimplemented.

## Built

- **Product and dashboard UI:** One-business-per-account dashboard walkthrough is
  approved. The UI covers business, devices, receipts, fiscal days, and alerts.
- **Dashboard authentication and live reads:** email/password sign-in verified
  by FastAPI, a server-side Next.js BFF, a short-lived service JWT for FastAPI,
  and server-side account-to-business resolution. Live mode loads the business
  profile, devices, receipts, fiscal-day summaries, and alerts, and supports
  alert acknowledge/resolve. Receipt and device detail screens fetch individual
  records through the BFF, including QR data, normalized lines, taxes, payments,
  and FDMS metadata, and device activity is scoped with the `device_id` receipt
  filter. Receipts, fiscal days, and alerts support cursor pagination beyond the
  first 100 records. Business API keys never reach the browser. Dashboard
  settings can list/create/revoke business or device-scoped API keys through the
  BFF; the plaintext token is shown once. Live receipt creation is limited to
  queue-only intake (not signed/submitted to ZIMRA); device onboarding and
  fiscal-day actions remain local-demo-only. Account provisioning is
  operator-assisted with a CLI. See [DASHBOARD_AUTH.md](./DASHBOARD_AUTH.md).
- **Backend foundation and database:** FastAPI app, validated settings,
  structured request logging, SQLAlchemy models, and Alembic migrations.
- **Receipt core:** Decimal validation, canonical idempotency, transactional
  numbering, normalized receipt details, credit/debit-note checks, zero/exempt
  tax-summary derivation when taxes are omitted, and persistent ordered queue
  claims with leases and bounded retries.
- **Protected APIs:** Business, device, receipt, fiscal-day, and alert reads
  enforce API-key tenant/device scope or the dashboard BFF principal. Receipt
  intake validates, numbers, and queues; it does not sign, submit, or claim
  printability. Fiscal-day counters are explicitly provisional.
- **Alert generation:** An idempotent reconciler covers blocked devices,
  failed fiscal-day closes, and accepted Red/Grey receipts. A separate worker
  scans devices on startup and at a configurable interval, with graceful
  shutdown. Email/webhook delivery is not included.
- **Tests:** Default backend suite, focused service tests, frontend mapping and
  mock-service tests, and opt-in PostgreSQL migration/concurrency/isolation
  tests. Latest local run: backend **129 passed, 9 skipped**; frontend
  **16 passed** in 3 files. PostgreSQL tests were skipped without
  `TEST_DATABASE_URL`.

## Roadmap status

| Phase | Status | Remaining work |
| --- | --- | --- |
| Product, protocol, and access discovery | PARTIAL / BLOCKED | Resolve ZIMRA access and protocol questions; confirm hosting, business-access, security, and operational decisions. |
| Dashboard, authentication, and BFF | PARTIAL | Live reads, detail fetches, cursor pagination, alert actions, API-key management, and queue-only receipt intake are connected; device/fiscal-day write workflows remain demo-only, and production deployment/secrets management is pending. |
| API contract | BUILT | Keep the contract aligned as remaining workflows are implemented. |
| Backend foundation and protocol spike | PARTIAL | Foundation exists; signing/hash/QR behavior remains blocked on reproducible ZIMRA vectors. |
| Data model and migrations | PARTIAL | Core schema and migrations exist; production database setup and release hardening remain. |
| Device lifecycle and FDMS client | NOT BUILT | Implement taxpayer/device verification, registration, configuration, ping, and certificate lifecycle after access is available. |
| Fiscal engine and receipt processing | PARTIAL | Server-side tax summary derivation exists only for unambiguous zero/exempt cases; verified non-zero tax calculation, signing, verified counters, and real FDMS acceptance remain. |
| Fiscal-day state machine and scheduler | PARTIAL | Current APIs are read-only; implement safe open/close transitions, scheduling, and reconciliation. |
| Durable worker, retries, and recovery | PARTIAL | Queue claims and retry storage exist; signing/submission, operational recovery, and FDMS fault testing remain. |
| Public API and dashboard integration | PARTIAL | Scoped reads, BFF authentication, typed dashboard mapping, API-key management, and queue-only receipt intake exist; add device lifecycle, fiscal-day actions, and the production signed receipt form. |
| Sandbox and SDKs | PARTIAL | A local simulator exists; build the isolated integration sandbox and publish reference integration material. |
| Operational alerts | PARTIAL | Core generation and periodic worker exist; add delivery, auditability, and remaining supported signal sources. |
| Security and release readiness | NOT BUILT | Complete threat review, key custody, deployment, backup/restore, monitoring, load testing, and independent reviews. |
| Controlled pilot and production launch | BLOCKED | Requires ZIMRA authorization, verified end-to-end behavior, completed release gates, and an operating partner. |

## Next planned work

1. Deploy and verify the dashboard auth/BFF path with a staging PostgreSQL
   database and operator-created email/password accounts; confirm secret
   custody, rotation, and production HTTPS configuration.
2. Fill in non-ZIMRA backend gaps: verified non-zero tax calculation rules,
   device lifecycle operations, and fiscal-day workflows. Then connect the
   remaining demo-only dashboard forms (device/fiscal-day).
3. Finish the isolated simulator/sandbox and operator recovery paths.
4. Add alert delivery and auditability after choosing the email provider and
   deciding whether webhooks are in MVP.
5. Complete production security, deployment, reliability, and pilot gates.
6. Implement and verify signing, QR derivation, and live FDMS operations only
   after receiving corrected ZIMRA vectors, test access, and an activated test
   device.

## External blockers and decisions

- Corrected, reproducible ZIMRA receipt and fiscal-day vectors, including
  counter ordering; test access, activation, and registered device model.
- Production hosting region, Postgres provider, secret/key-management service,
  and deployed dashboard session/BFF secrets. Whether more than one human user
  per business is required.
- Email provider, webhook scope, retention policy, legal/data-protection
  review, and a design partner.

## Update policy

Update this file whenever a meaningful build slice is completed: revise the
last-reviewed date and phase status, record what was added and how it was
validated, and move unfinished items to the next-work list. Mark protocol
behavior as ZIMRA-verified only after the actual ZIMRA test-environment gate
passes; unit or simulator tests alone do not satisfy that gate.
