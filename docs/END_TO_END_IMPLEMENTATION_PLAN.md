# End-to-End MVP Implementation Plan

Status: working plan, updated 6 December 2026
Purpose: define the build order, engineering standards, and evidence required to ship the fiscalization MVP safely. The mock-data frontend walkthrough and one-business-per-account workflow are approved; protocol-independent fiscal engine work is underway.

For the concise, maintained snapshot of completed and remaining work, see
[BUILD_STATUS.md](./BUILD_STATUS.md).

## 1. Product outcome

Build a hosted service for a business account holder to manage ZIMRA-registered fiscal devices, enter invoices in the dashboard, and connect POS/ERP integrations scoped to that business. One account maps to one business and can contain multiple devices. The service must preserve receipt numbering and hash-chain order, prevent duplicate fiscal submissions, protect device private keys, and make failures visible and recoverable.

The MVP does **not** include a full POS/accounting/inventory product, staff roles, customer-held keys or HSMs, offline batch-file mode, fuel devices, buyer-side VAT checking, WhatsApp alerts, multi-region hosting, or self-service billing. A thin dashboard invoice-entry flow is included.

## 2. Current baseline and hard blockers

- The repository has a Next.js/TypeScript dashboard and a Python backend foundation with SQLAlchemy models, Alembic migrations, and a durable receipt-queue store. It does not yet have a deployed service or verified ZIMRA signing/submission flow.
- The mock dashboard now models one business per account, with multiple devices. Its walkthrough is approved. A typed server-side client now loads protected business, device, receipt, fiscal-day, and alert reads, with live alert acknowledge/resolve. The reduced demo onboarding and receipt forms remain illustrative and must be expanded before their live workflows are enabled.
- Receipt signing and hash-chain code is **not verified**. The receipt hash examples in the supplied ZIMRA v7.2 PDF do not reproduce the printed outputs, the QR examples do not provide the device-signature inputs needed to derive QR data, and the fiscal-day counter sort rule conflicts with its worked example.
- Do not transmit generated receipts or fiscal-day reports to FDMS until ZIMRA provides corrected, reproducible vectors and the implementation passes the ZIMRA test environment.
- End-to-end testing also requires ZIMRA test access, an activated test device, and ZIMRA's registered `DeviceModelName` and `DeviceModelVersionNo`.
- Email/password dashboard authentication and the Next.js BFF are implemented. Deployed session/BFF secrets remain deployment configuration. MVP provisioning is operator-assisted with one login account per business; whether more than one human user per business is needed, production hosting, database host, and the secrets manager remain decisions to confirm.

The ZIMRA, hosting, and customer-discovery questions remain open while the mock-data frontend is built. They must not be hidden by mock screens or treated as resolved. Do not use a simulator or a unit test as a substitute for ZIMRA acceptance.

## 3. Target architecture

```text
Business account holder          POS / ERP integration
   | dashboard session                 | HTTPS + business API key
   v                                      |
Next.js dashboard (mock first)            |
   |                                      |
   +------------------+-------------------+
                      v
                 FastAPI API ------------- Postgres
                      |                         |
                      +--- Python worker --------+--- mTLS --- ZIMRA FDMS
                               |
                               +--- fiscal-day scheduler / alerts
```

Build and review the dashboard first against an isolated mock-service interface. Once its user journeys and states are approved, replace that adapter with the real API without embedding mock data in production paths. Keep the API, worker, domain rules, persistence, and FDMS protocol integration as separate modules in one backend codebase initially. The API accepts and validates work; the worker owns ordered FDMS submissions and key use. Postgres is the system of record. The frontend calls only the public API after backend integration.

The proposed stack is Python, FastAPI, SQLAlchemy, Alembic, Postgres, and a TypeScript dashboard (the current design proposes Next.js). Hosting choices are not final; make and document them before deployment work begins.

## 4. Build sequence and exit gates

### Phase 0 — Resolve product, protocol, and access questions

**Work**

1. Ask ZIMRA for a complete receipt signing vector containing the exact source fields, concatenated string, SHA-256 digest, signature, and QR data; request the equivalent fiscal-day vector.
2. Ask ZIMRA to clarify fiscal-day counter ordering and whether the registered platform device model can serve devices across multiple taxpayer accounts.
3. Obtain test-environment account access, a registered test device, activation key, model name, and model version.
4. Confirm the first business design partner, POS/ERP integration shape, and user-facing MVP needs.
5. Decide the initial hosting region, Postgres provider, secret manager, API domains, and alert email provider. Record assumptions and owners.
6. Review Zimbabwe data-protection, fiscal record-retention, and contractual requirements with qualified advisers before production data or keys are accepted.

**Exit gate**

- Protocol ambiguities are answered in writing or clearly tracked as blockers.
- Test credentials and keys are available through a secure channel, never in source control or chat logs.
- Initial hosting and operational owners are recorded.

This work continues in parallel with the frontend. Lack of ZIMRA access must not prevent a mock-data UI walkthrough, but it does block claims of protocol correctness and any real FDMS submission.

### Phase 1 — Complete the frontend using mock data

Build the whole MVP dashboard as a realistic, navigable product before implementing backend features. Use deterministic mock records and a mock service adapter; do not make real network calls or imply that mock activity was accepted by ZIMRA.

**Work**

1. Establish the frontend app in `frontend/` using Next.js and TypeScript, with documented local development, lint, type-check, and test commands.
2. Build the shared application shell: navigation, page layout, responsive behavior, accessible controls, loading/empty/error states, and a clearly visible demo-data indicator.
3. Implement the core user journeys with mock data:
   - overview: device health, fiscal-day status, recent receipts, and actionable alerts;
   - one business profile and its devices: taxpayer/configuration summary, device detail, and a staged device-onboarding walkthrough without selecting another tenant;
   - receipts: list/filter, receipt detail, validation status and rule explanation, and a clearly simulated receipt submission flow;
   - fiscal days: current state, counters/summary, and simulated open/close actions with confirmation and failure states;
   - alerts: severity, affected resource, acknowledgement/resolution states, and recommended next action;
   - settings needed for the MVP dashboard, without inventing staff roles, billing, or permissions behavior that has not been agreed.
4. Put all mock reads and mutations behind a typed mock-service interface and fixtures. Keep domain types separate from visual components so the adapter can later be replaced by real API calls.
5. Make every action's outcome explicit. Label all generated records and simulated transitions as demo data; never display simulated receipts as signed, submitted, or ZIMRA-accepted.
6. Add focused frontend tests for key navigation, representative loading/empty/error states, and simulated actions. Verify keyboard access, semantic structure, and responsive layouts.

**Exit gate**

- A user can walk through the complete dashboard MVP without backend services, from overview through device, receipt, fiscal-day, and alert workflows.
- The user has reviewed the screens and behavior and approves the workflows before backend feature implementation begins.
- Mock-only behavior is unmistakable, deterministic, and isolated behind the service boundary. The UI does not claim ZIMRA acceptance or hide failure states.

### Phase 2 — User walkthrough and API contract freeze

**Work**

1. **Accepted 4 December 2026:** The user reviewed and approved the mock frontend walkthrough. The scenario list remains an acceptance guide; this approval does not claim every scenario was individually exercised.
2. **Completed 4 December 2026:** Align the mock view to one business per account: business profile, multiple devices, device onboarding without tenant selection, and invoice submission using a device owned by the account.
3. **Completed 5 December 2026:** Record approved terminology, navigation, required fields, status transitions, permissions assumptions, and error recovery in `API_SPEC.md`. The MVP contract now resolves synchronous receipts, canonical health values, close failures, device verification/registration, and alert acknowledge/resolve transitions.
4. Derive the API resources, request/response shapes, pagination, idempotency behavior, and error states from the approved screens. Resolve business scope from the authenticated account/key, never from a caller-selected business ID. Keep protocol-specific fields explicitly provisional until confirmed against ZIMRA.
5. Separate must-have MVP workflows from deferred or illustrative screens. Remove unsupported assumptions rather than building backend behavior just to satisfy a mock.
6. Agree on any remaining UI or workflow changes before backend endpoints and persistence are implemented.

**Exit gate**

- The user understands and approves the frontend flows and terminology.
- A documented UI-to-API contract covers every real data dependency and action in the approved MVP.
- No mock-only feature is mistaken for a backend requirement unless the user confirms it.

### Phase 3 — Backend foundation and protocol spike

**Work**

1. Complete backend-specific engineering foundation: CI, formatting, linting, typing, tests, validated configuration, structured logs, request IDs, safe API errors, and health checks.
2. Keep the monorepo boundaries clear: `backend/`, `frontend/`, `docs/`, and root-level repository configuration.
3. Put FDMS protocol code in an isolated module with no web or database dependencies.
4. Turn every corrected ZIMRA example into a golden test: exact signing string, SHA-256 bytes/encoding, signature verification, QR payload, verification code, and certificate/CSR properties.
5. Use decimal/integer-cent arithmetic; define exact text encoding, local timestamp formatting, tax ordering, optional-field handling, and signature encoding from ZIMRA's response.
6. Test supported key generation and certificate operations using newly generated test keys. Never use example private keys from the spec.
7. Review the protocol implementation independently and run the golden vectors before considering any FDMS call path enabled.

**Standards**

- Make small, reviewable changes with one coherent purpose.
- Use explicit types, named domain values, and clear boundaries; avoid global mutable state.
- Keep secrets, local databases, caches, virtual environments, and generated files out of Git.
- CI must run from a clean checkout and fail on formatting, type, lint, test, or security checks.

**Exit gate**

- CI passes on a clean checkout and a new contributor can run the documented checks.
- Every implemented signing/hash/QR path matches a complete ZIMRA test vector byte-for-byte.
- No placeholder, guessed ordering, guessed normalization, or unexplained encoding remains.
- Mark protocol work **unverified** until the test-environment receipt flow passes.

**Stop condition**

If ZIMRA does not clarify the inconsistent examples, do not implement or claim verified receipt hash, device signature, QR-data derivation, or fiscal-day signing. Continue only on other independent MVP work.

### Phase 4 — Domain model, database, and migrations

**Work**

1. Finalize the entities and constraints for business tenants, account identity mapping, business-scoped integration keys, devices, device keys, device tax configuration, fiscal days/counters, receipts/lines/taxes/payments, alerts, webhook endpoints/deliveries, audit events, and FDMS-call metadata.
2. Use Alembic migrations as the sole production schema change mechanism. Make migrations reversible where practical and test both fresh creation and upgrade paths.
3. Use `NUMERIC`/`Decimal` for amounts, explicit local timestamps for ZIMRA values, UTC-aware timestamps for service events, and stable UUIDs for internal identifiers.
4. Enforce database uniqueness for taxpayer invoice idempotency, device global receipt numbers, per-day receipt counters, and one active fiscal day per device.
5. Resolve tenant ownership from the authenticated business account in repository/service queries. Add Postgres row-level security only as a documented, tested defense-in-depth layer; do not rely on it as the only isolation mechanism.
6. Add indexes from real query patterns and verify them with representative query plans.

**Exit gate**

- Migrations create the schema on the supported Postgres version.
- Constraints reject duplicate invoice identifiers and duplicate receipt/day counters.
- Tests prove a business account cannot read or mutate another business's data.

### Phase 5 — FDMS client and device lifecycle

**Work**

1. Implement typed request/response models for only the FDMS endpoints needed by onboarding, configuration, ping, fiscal days, receipt submission, and certificate renewal.
2. Include the ZIMRA-registered device model name/version headers on every applicable call.
3. Implement environment-specific base URLs, timeouts, TLS validation, client-certificate handling, response parsing, and explicit error mapping.
4. Implement `verifyTaxpayerInformation`, device registration, CSR/certificate processing, `getConfig`, `getStatus`, `ping`, and renewal using newly generated keys and ZIMRA-approved test information.
5. Validate every FDMS response before persisting it. Redact activation keys, private keys, certificates as appropriate, authorization headers, and receipt personal data from logs.
6. Make registration retry behavior safe: persist lifecycle state and prevent accidental duplicate registration or loss of the one-time activation key.

**Exit gate**

- On the ZIMRA test environment, onboard a test device, verify taxpayer details, fetch configuration, ping, and renew/inspect certificate lifecycle.
- Request/response fixtures and sanitized diagnostics cover expected FDMS failures.

### Phase 6 — Fiscal engine and receipt processing

**Progress (5 December 2026):** Implemented protocol-independent Decimal validation, canonical request hashing, taxpayer/invoice idempotency, transactional per-device/day number reservation, a leased persistent worker store with bounded retry backoff and strict head-of-line blocking, normalized receipt line/tax/payment persistence, tax-configuration checks, provisional fiscal-day counter projection, and a business/device-scoped API-key lifecycle service that stores only key hashes. Protected business/device/receipt read routes and a queue-only receipt-create route enforce API-key scope. Receipt notes require an accepted original in the same business and enforce currency, date, tax-ID, and cumulative credit limits. The public receipt adapter currently requires tax summaries and never claims signing, FDMS submission, or printability. PostgreSQL integration tests run migrations in an isolated schema and cover concurrent receipt numbering/idempotency, ordered worker claims and lease recovery, and business/device API-key isolation for device and receipt reads. At that point, dashboard BFF/OAuth provisioning, verified tax calculation and signing, counter reconciliation after FDMS acceptance, and live FDMS behavior remained; the dashboard slice was completed on 6 December.

**Work**

1. Implement receipt input validation from the confirmed ZIMRA rules: field lengths/enums, tax/config matching, line and tax arithmetic, payment reconciliation, VAT/HS-code rules, buyer fields, credit/debit-note references, and receipt-date bounds.
2. Convert incoming decimal strings to `Decimal`; reject non-finite, over-precision, or ambiguous values. Never use binary floating-point for money.
3. Implement idempotency transactionally: same taxpayer/invoice number and same canonical request returns the stored receipt; same invoice number with a different request returns a conflict.
4. Serialize numbering, counter updates, hash-chain state, and receipt creation with a per-device database lock and transaction. Failed transactions must not consume numbers or leave counters partially applied.
5. Persist immutable signed receipt payloads and exact bytes/strings needed to retry the same submission. Never recompute a different receipt during retry.
6. Submit strictly in ascending global receipt number order. A failure at number N blocks later numbers for that device until reconciled.
7. Process credit/debit notes only against validated original receipts and enforce currency, age, tax-line, and amount rules.
8. Apply fiscal-day counters atomically with the corresponding receipt and reconcile the locally derived counters against FDMS before close.

**Exit gate**

- Golden unit tests pass; Postgres concurrency tests prove parallel requests cannot duplicate or skip receipt numbers.
- Replayed requests, duplicate delivery, worker restart, and submission timeout do not create a second fiscal receipt or break order.
- ZIMRA test environment accepts a valid invoice and a credit/debit-note scenario.

### Phase 7 — Fiscal-day state machine and scheduler

**Work**

1. Implement explicit allowed transitions: Closed → Opened → CloseInitiated → Closed or CloseFailed; a failed close can be retried after reconciliation.
2. Reconcile local state with FDMS before open/close actions; FDMS is authoritative for device and fiscal-day status.
3. Schedule open, close, ping, certificate-renewal checks, and day-end warnings per device and Zimbabwe local time.
4. Refuse new receipts when no day is open, a day has expired, a close is in progress, or device configuration/status prohibits receipts.
5. Calculate and submit counters from persisted receipts; block close on unresolved Red/Grey receipts or counter mismatches.
6. Make scheduler tasks idempotent and safe across restarts or multiple worker replicas. Use database leases/locks with bounded expiry and observable ownership.
7. Surface manual-close instructions only where FDMS rules support them, with an audit record of operator actions.

**Exit gate**

- Test a complete day open → multiple receipts → close cycle against FDMS.
- Simulated restart, duplicate schedule execution, connectivity loss, and failed close recover without double-open/close or lost state.

### Phase 8 — Durable worker, retries, and recovery

**Work**

1. Implement a database-backed job/receipt claim mechanism with per-device ordering. The database, not in-memory queues, is the durable source of truth.
2. Classify errors as retryable, permanent, or operator-action-required. Use bounded exponential backoff with jitter and documented maximum age/attempt policy.
3. Preserve the same signed payload and idempotency identity on retries. Never skip a failed global receipt number.
4. Ensure worker shutdown releases or expires leases safely; use graceful shutdown and bounded in-flight work.
5. Add dead-letter/operator review state only if a receipt can be safely halted without violating numbering or fiscal rules.
6. Provide commands/runbooks to inspect and recover stuck receipt and fiscal-day state without direct ad-hoc database edits.

**Exit gate**

- Fault-injection tests cover timeout before submit, timeout after FDMS accepts, duplicate acknowledgement, worker crash, DB reconnect, and device blocking.
- Two full simulated fiscal days with representative volume complete with no duplicate/skip, stuck queue, or unexplained counter drift.

### Phase 9 — Public backend API and frontend integration

**Progress (5 December 2026):** Added API-key-protected reads for the business
profile, device list/detail, and receipt list/detail. A queue-only receipt
intake endpoint validates, numbers, and persists receipts with `status: queued`;
it never claims FDMS acceptance or printability. Results are tenant-scoped from
the key; a device-scoped key sees only its assigned device and receipts. Device
reads expose stored configuration and timestamps, not live FDMS health. Receipt
list reads support keyset pagination and documented filters; details include
normalized children and FDMS acknowledgements without signing material.
Read-only fiscal-day summary, history, and counter routes expose stored data,
enforce the same key scope, and explicitly mark counter projections as
provisional. Alert listing and acknowledge/resolve routes enforce business and
device scope and implement the idempotent alert state transitions; alert
generation is provided by an internal reconciler for stored blocked devices,
failed fiscal-day closes, and accepted Red/Grey receipts. Periodic scheduling
and outbound delivery remain separate operational work.

**Progress (14 December 2026):** The approved dashboard now has a typed
server-side client and a live/demo provider boundary. Live mode loads the
business profile, devices, receipts, fiscal-day summaries, and alerts through
Next.js BFF route handlers, and supports alert acknowledge/resolve, API-key
management, and queue-only receipt intake. Signed-in identity is email/password
credentials verified by FastAPI; the BFF mints a 60-second service JWT that
FastAPI verifies before resolving the account subject to a business. Account
provisioning is operator-assisted through a CLI, with unique constraints
enforcing one account per business. Live mode does not fall back to mock data,
and device onboarding and fiscal-day actions remain local-demo-only. See
`DASHBOARD_AUTH.md`. Production deployment, key rotation, verified non-zero tax
calculation, and the remaining management/action APIs are still pending.

**Work**

1. Implement versioned FastAPI routes for business profile, business-scoped API-key management, devices, receipt create/read/list, fiscal-day status/actions, health, and alerts.
2. Hash API keys at rest, show secrets once, support revocation/rotation, enforce least privilege, and rate-limit sensitive or expensive operations.
3. Validate request schemas and ownership at the boundary; call domain services rather than embedding fiscal rules in route handlers.
4. Return stable RFC 7807-style errors with safe details and ZIMRA rule codes where appropriate. Avoid leaking whether another business's resource ID exists.
5. Define receipt response semantics (synchronous vs `202` accepted for processing) based on measured FDMS latency and safe print behavior; do not promise a signed/printable receipt before the required signing behavior is verified.
6. Add pagination, request-size limits, timeouts, idempotency documentation, OpenAPI examples, and backward-compatibility policy.
7. Continue replacing demo-only workflows with the typed API client as their backend contracts are implemented. Preserve the approved user experience while mapping real API loading, empty, permission, validation, and server-error states explicitly.

**Exit gate**

- The approved dashboard works against the real API, and a sample POS client can onboard a test device, submit/read receipts, inspect fiscal-day state, and receive safe, stable errors.
- Contract tests verify authentication, tenant isolation, idempotency, and response schemas.

### Phase 10 — Integration sandbox and SDKs

**Work**

1. Implement a sandbox isolated from production credentials, keys, data, and FDMS base URLs for business-owned POS/ERP integrations.
2. Build deterministic simulator scenarios for Green, Yellow, Red, Grey, missing sequence, timeout, invalid device/configuration, and fiscal-day close failures.
3. Mark simulator receipts and responses clearly as simulated; never present them as ZIMRA-accepted receipts.
4. Publish one reference client first; add TypeScript/Python clients only when the API contract is stable.
5. Include retry-safe examples, money-as-decimal-string handling, API-key setup, webhook verification, and troubleshooting.

**Exit gate**

- A partner can integrate against the sandbox using only published docs and can trigger each supported failure scenario.
- Production and sandbox data/credentials are demonstrably separated.

### Phase 11 — Operational alerts and support workflows

**Progress:** Added an internal, per-device serialized reconciler for blocked
devices, `CloseFailed` fiscal days, and accepted Red/Grey receipts. Repeated
conditions update one open or acknowledged alert; cleared conditions are not
auto-resolved, and a still-active condition after manual resolution creates a
new alert. A standalone process now scans devices at a configurable interval
and handles graceful shutdown. Email/webhook delivery and an alert audit trail
are not wired yet.

**Work**

1. Implement email delivery with bounded retries and auditability; the dashboard views and interactions are already built against mocks.
2. If webhooks are included in MVP, sign each payload, use event IDs, support replay-safe consumers, and retry with bounded backoff.
3. Verify that real data uses the same approved UI states and that stale, permission-denied, and error conditions remain visible.

**Exit gate**

- A design partner can diagnose and resolve common device/receipt/day issues through the completed dashboard without engineering access or direct database changes.

### Phase 12 — Security, reliability, and release readiness

**Work**

1. Threat-model tenant boundaries, credential theft, API-key abuse, device-key extraction, replay, insider access, webhook SSRF, database compromise, and service outages.
2. Implement envelope encryption with a production secret manager/KMS. Restrict key decryption to the worker signing process; never return private keys or log secrets.
3. Add key-access audit events, rotation/renewal procedures, encrypted backups, restore drills, and key-loss/re-registration runbooks.
4. Verify TLS, secure headers, CORS allowlists, authentication/authorization, rate limits, request validation, dependency versions, and safe error/log redaction.
5. Add metrics and alerts for queue age/depth, failed FDMS calls, ping status, certificate expiry, Red/Grey receipts, fiscal-day close, DB health, and alert-delivery failures.
6. Define SLOs and on-call ownership from observed pilot requirements; set bounded timeouts, retries, connection pools, and resource limits.
7. Load-test realistic receipt rates and contention; run migration/rollback and backup-restore drills.
8. Obtain independent security review and legal/data-protection review before live taxpayer data or production keys.

**Exit gate**

- No unresolved critical/high security findings; tenant isolation, restore, key custody, and incident-response checks pass.
- ZIMRA end-to-end scenarios pass, including device registration, receipt submission, retry/replay, certificate lifecycle, and clean fiscal-day close.

### Phase 13 — Controlled pilot and production launch

**Work**

1. Pilot first with design partners on ZIMRA test environment; collect integration issues and operational evidence.
2. Approve live operation only after ZIMRA authorizes it, legal/data-protection review is complete, test exit gates pass, and a named operator owns incidents.
3. Start with a small number of explicitly approved production devices and staffed monitoring.
4. Use gradual rollout, feature flags for non-protocol behavior, tested rollback plans, and reviewed DB migrations.
5. Review incidents, support burden, adoption, and willingness to pay. Reprioritize based on observed customer need.

**Exit gate**

- Partners operate for multiple fiscal days without manual engineering intervention, duplicate/skip, unexplained rejection, or stuck close.
- Production access, data handling, operational ownership, backup recovery, and support process are approved.

## 5. Cross-cutting engineering standards

### Correctness and maintainability

- **DRY:** centralize shared fiscal rules, serialization, validation, and error mapping; do not create premature generic frameworks or share abstractions across unrelated boundaries.
- **SOLID / separation of concerns:** route handlers orchestrate; domain services enforce rules; repositories persist; FDMS adapters translate protocol; workers coordinate durable operations.
- **KISS and YAGNI:** ship only the agreed gateway MVP. Avoid speculative features, distributed components, and abstractions without a demonstrated need.
- **Single source of truth:** ZIMRA configuration is authoritative for taxes and device status; Postgres is authoritative for our accepted work and processing state.
- **Explicit invariants:** encode uniqueness, state transitions, ordering, and tenant ownership in both domain logic and database constraints where possible.
- **No hidden failures:** errors are surfaced, classified, logged safely, and observable. Never swallow exceptions or return success-shaped fallbacks.
- **Reviewability:** small diffs, clear names, no unexplained magic values, comments only for non-obvious rules, and design changes reflected in docs.

### Security and privacy

- Least privilege for API keys, database roles, service accounts, humans, and worker permissions.
- Deny by default; authorize every resource access by business ownership, including nested resources and background jobs.
- Store only required personal/taxpayer data, document retention, and restrict operational access.
- Use TLS in transit, encryption at rest, managed keys, rotation, and audited access for secrets.
- Keep production credentials and private keys out of logs, error responses, fixtures, and source control.
- Validate all external input; bound request size, concurrency, retries, and response time.
- Protect webhook delivery from SSRF: allow only approved destinations or block private/link-local/metadata addresses, validate DNS/resolution at connection time, and re-check redirects.
- Never weaken TLS verification to make test connectivity work.

### Testing and verification

- Unit tests for deterministic domain rules and confirmed protocol vectors.
- Property/boundary tests for amounts, timestamps, identifiers, rounding, state transitions, and request canonicalization.
- Integration tests against the supported Postgres version for locks, uniqueness, transactions, and migrations.
- Contract tests for our public API and sanitized FDMS fixtures.
- Fault-injection tests for timeouts, duplicate submits, partial failures, restarts, and out-of-order work.
- End-to-end tests against ZIMRA test environment; label the exact environment and date for every protocol pass.
- Do not use simulator success, mocks, or a passing unit suite as evidence that ZIMRA accepts a signature.

### Operations and delivery

- Reproducible builds; pinned dependencies; CI required before merge.
- Separate dev/test/staging/production settings, databases, keys, and FDMS targets.
- Use migrations, backups, restore drills, documented rollback, and no manual schema mutation.
- Structured logs with correlation IDs and redaction; metrics and actionable alerts; no secrets or unnecessary receipt PII.
- Runbooks for onboarding, certificate renewal, queue recovery, Red/Grey triage, close failure, key restore, and incident response.
- Production deploys are reviewed, observable, gradual, and reversible.

## 6. Definition of done for the MVP

The MVP is complete only when all of the following are true:

- The user-approved frontend workflows are complete, accessible, responsive, and integrated with the real API; mock/demo mode is visibly separate from real taxpayer and ZIMRA data.
- A business account holder can authenticate, register an authorized test/live device, and confirm taxpayer configuration; an authorized POS/ERP integration can act only for that business.
- A valid invoice, credit note, and debit note follow ZIMRA rules and pass ZIMRA test-environment checks.
- Receipt numbering, counters, hash chain, idempotency, ordered retries, and fiscal-day close survive duplicate requests, timeouts, and worker restarts.
- Device private keys are encrypted, worker-only, audited, backed up, and restore-tested; secrets never appear in logs or API responses.
- Device, receipt, fiscal-day, certificate, queue, and alert status are visible with safe recovery instructions.
- The sandbox and API documentation support an independent POS/ERP integration for a business account.
- Security, privacy, operational, and live-use approvals are complete before production activation.
- Every protocol feature is labelled accurately as **unit-tested**, **ZIMRA-test-verified**, or **not yet verified**.

## 7. Decisions to keep visible

Track an owner, decision date, evidence, and impact for each:

1. ZIMRA corrected receipt and fiscal-day test vectors; counter sort order.
2. Test access, activation keys, registered device model name/version, and multi-taxpayer policy.
3. Hosting region/provider, Postgres provider, secret manager/KMS, and email sender.
4. Whether to reuse a ZIMRA library after code/spec comparison and licence review.
5. Receipt API synchronous/asynchronous semantics and safe print behavior.
6. API-key scopes, webhook inclusion, and retention period.
7. First design partners, integration expectations, support owner, and pilot pricing.

Revisit decisions when new ZIMRA responses, test-environment behavior, legal advice, or customer evidence changes the assumptions.
