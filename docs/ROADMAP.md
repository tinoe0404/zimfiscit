# Roadmap: Fiscal Gateway MVP

Status: draft v0.2, 4 December 2026
Follows `SYSTEM_DESIGN.md`, `DATABASE_DESIGN.md` and `API_SPEC.md`.

**Product decision:** one business per account, multiple devices per business, with POS/ERP API credentials scoped to that business. The account holder is the only documented human actor; staff roles remain out of MVP pending evidence.

## 1. What is verified and what is assumed

- **Verified by reading and visually checking the source PDF:** ZIMRA's Gateway API spec v7.2 sections 1 to 13, including QR rules, CSR/certificate examples and receipt/fiscal-day signing rules. Worked examples contain unresolved inconsistencies; signing is not verified.
- **Unconfirmed:** whether ZIMRA permits the registered platform device model to serve devices belonging to multiple taxpayer accounts; test activation keys may also delay onboarding.
- **Assumed:** team size and hosting. No delivery dates are committed; estimates depend on availability and external ZIMRA access.

## 2. Planning assumptions

- **Team [assumption]:** timeline depends on team size and availability. Keep the order below even if work is part-time.
- **Stack:** Python/FastAPI, Postgres, and a Next.js/TypeScript dashboard are proposed. Hosting for the API and worker is not yet chosen.
- **Frontend-first:** the one-business-per-account dashboard is built and reviewed. Its live read integration, email/password sign-in, BFF boundary, and alert actions are implemented; remaining demo-only write workflows wait on their backend contracts. ZIMRA access and product discovery continue in parallel.

## 3. Parallel discovery (starts immediately)

Not engineering work, but it decides whether the rest holds.

1. **Email ZIMRA.** Ask for test-environment access and activation keys. Confirm whether the platform's registered device model may be used for devices across multiple taxpayer accounts. Also ask whether there is a sanctioned way for buyers to check supplier invoices in bulk and how long VFD onboarding takes.
2. Ask ZIMRA for a complete signing/hash test vector and resolve the fiscal-day counter-order discrepancy before implementing those parts.
3. **Check licences** of the open-source ZIMRA libraries you may reuse.
4. **Pick hosting** for the API and worker, and confirm Neon's cold-start and connection behaviour.
5. **Start customer interviews.** Aim for 15 to 20 over the first three weeks, using the earlier question list.

## 4. Build order

| Order | Focus | What gets built | Exit test |
| --- | --- | --- | --- |
| 1 | Complete frontend with mock data | Next.js/TypeScript app with overview, one business profile, multiple devices, receipts, fiscal days, alerts, and agreed settings. Typed mock-service boundary, deterministic scenarios, demo-data labeling, accessible/responsive layouts, and explicit loading/empty/error states | User can walk through the complete dashboard and simulated success/failure scenarios without a backend, and approves the workflows |
| 2 | Align and freeze workflows | Adapt the multi-business mock view to one business per account; confirm terminology, fields, status transitions, error recovery, and UI-to-API contract | Every approved screen and action has a documented backend data/operation requirement; tenant scope is derived from the authenticated account |
| 3 | Backend foundation and protocol spike | Backend CI/configuration/observability; isolated FDMS protocol module and only reproducible ZIMRA vectors. Signing/hash/QR stay blocked until examples are clarified | CI passes; protocol vectors reproduce exactly. Protocol remains unverified until accepted in ZIMRA's test environment |
| 4 | Data model and fiscal engine | Postgres migrations, tenant isolation, validation, idempotency, numbering, counters, hash-chain state, worker, retries, fiscal-day state machine | Integration and fault tests prove no duplicate/skipped receipts or corrupted day state; ZIMRA test flow passes when access is available |
| 5 | API and frontend integration | Authenticated API for approved workflows; replace mock adapter with typed API client; map real loading, permission, validation, and failure states | Dashboard and sample POS client work against the API with contract, authorization, and idempotency tests |
| 6 | Sandbox, hardening, and pilot | Clearly isolated POS/ERP integration simulator, docs/SDK, alerts, security and restore checks, business design-partner test pilot | Partners can diagnose issues without engineering access; production remains gated on ZIMRA approval and all release checks |

## 5. Gates

Stop and decide at each gate. Do not slide past one.

- **Gate A: the frontend is understood.** The user has walked through and approved the mock-data frontend before backend feature work begins.
- **Gate B: the protocol works.** A test device registers, sends a valid receipt and closes a day. Signing/hash remain blocked until the PDF example inconsistencies are resolved and ZIMRA test access validates the implementation; do not mark this gate complete without that test.
- **Gate C: the core is reliable.** Two clean days under failure tests. If receipts duplicate, skip numbers, or a day sticks, fix that before adding features.
- **Gate D: someone else can use it.** At least one design partner has run it for several days without help. If none will, the problem is the product or the offer, not the code.
- **Market gate, by week 3:** continue only if at least 5 of the 15 to 20 people interviewed describe a recent fiscal problem that cost them money or days, and say they would pay about the price points in the report. Otherwise rethink the product or stop. Treat this as a decision rule, not a measured threshold.

## 6. MVP is done when

- Registering a test and a live device takes minutes, not a support call.
- Receipts, credit notes and debit notes go through with correct numbers, hashes and counters.
- Fiscal days open and close by themselves.
- A repeated request never creates a second receipt.
- Red and Grey receipts, expiring certificates and failed closes raise alerts with a fix.
- Private keys are encrypted, never logged and never returned by any API, and a restore from backup has been tested.
- A business can use the dashboard, and its POS/ERP integration can use the docs and sandbox with business-scoped credentials.

## 7. Out of scope for the MVP

- A full POS, accounting, inventory or stock-management product (a thin invoice-entry flow is included).
- Hardware devices and ZIMRA's Offline operating mode (batch file upload).
- Buyer-side checking of supplier invoices.
- Fuel fiscal devices.
- Customer-held keys, and hardware security modules.
- WhatsApp alerts (email first).
- Multi-region hosting, billing and public self-service sign-up. Invoice manually at first.

## 8. After the MVP (only if the gates pass)

In rough order, to be reconsidered with customer feedback:
1. WhatsApp alerts and an operations view across many clients, for accounting practices.
2. The input-VAT assurance product for buyers, if ZIMRA confirms a sanctioned way to check invoices in bulk.
3. Customer-held keys for cautious customers.
4. ZIMRA Offline mode file upload.
5. A vertical POS, such as pharmacy, built on the gateway.

## 9. Risks

| Risk | Effect | What to do |
| --- | --- | --- |
| ZIMRA is slow to issue test access or activation keys | Protocol and live integration gates are blocked; non-protocol dashboard and backend work can continue | Ask early and follow up often. Build tests only for reproducible examples; do not claim ZIMRA verification |
| ZIMRA does not allow one registered platform model to serve devices across taxpayer accounts | Device onboarding or model registration may need a ZIMRA-approved per-taxpayer approach | Get the answer in writing before real onboarding; keep model-registration behavior configurable only after the rule is confirmed |
| Signing or hash code is wrong | Receipts rejected, days stuck | Do not implement from ambiguous examples. Use corrected vectors, then test every rule on ZIMRA's test environment |
| ZIMRA's test or live service is unstable | Flaky tests, delays | ZIMRA's own strategic plan lists FDMS glitches as a taxpayer problem. Add retries and keep a simulator for our own tests |
| Key theft | Fake receipts under a customer's identity | Encryption, audit log, least access, and an independent security review before production |
| Free hosting limits or cold starts | A missed day open or close | Run the worker on an always-on host. Verify Neon behaviour for the worker |
| Reused open-source code is flawed or has a restrictive licence | Bugs or legal trouble | Review against the spec, and check the licence before using any |
| Not enough customer demand | Product nobody pays for | Interview from week 0 and use the market gate |
| Data-protection rules for holding keys and buyer details | Legal exposure | Get legal advice before real customers |

## 10. Weekly routine

- Monday: pick the current phase's exit test and write it down.
- Friday: run the exit test appropriate to the phase (a mock-data walkthrough first; live ZIMRA tests only when access and verified protocol behavior permit). Record what passed, what failed, and what changed in the design docs.
- Update the four design documents when reality differs from them. They are working notes.
- Keep a short log of every ZIMRA error you hit and what fixed it. It becomes your best documentation.

## 11. Open decisions

1. Team size and who owns customer conversations.
2. Hosting platform and region for API and worker.
3. Corrected signing/hash test vectors and fiscal-day counter ordering from ZIMRA.
4. Whether to reuse an open-source ZIMRA library or write our own client.
5. First business design partner and POS/ERP integration.
6. Pricing model and price points.
