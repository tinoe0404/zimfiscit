# Roadmap: Fiscal Gateway MVP

Status: draft v0.1, 4 December 2026
Follows `SYSTEM_DESIGN.md`, `DATABASE_DESIGN.md` and `API_SPEC.md`.

## 1. What is verified and what is assumed

- **Verified by reading and visually checking the source PDF:** ZIMRA's Gateway API spec v7.2 sections 1 to 13, including QR rules, CSR/certificate examples and receipt/fiscal-day signing rules. Worked examples contain unresolved inconsistencies; signing is not verified.
- **Informal and unconfirmed:** one person says ZIMRA lets one provider serve many businesses' devices, and that waiting for ZIMRA activation keys is the slow part of onboarding.
- **Assumed:** every duration below, the team size, and hosting. Marked **[assumption]**.

## 2. Assumptions behind the timeline

- **Team [assumption]:** two engineers building full-time, and one person (a founder or either engineer, part-time) talking to customers and ZIMRA. If the team is smaller or part-time, multiply the weeks accordingly; the order stays the same.
- **ZIMRA test access arrives within the first two weeks.** If it takes longer, weeks 1 to 2 slip, because nothing can be tested without a registered test device.
- **Stack:** Python/FastAPI, Postgres on Neon, Next.js dashboard, as decided earlier. Hosting for the API and worker is not yet chosen.

## 3. Week 0 (starts today, runs alongside everything)

Not engineering work, but it decides whether the rest holds.

1. **Email ZIMRA.** Ask for test-environment access and activation keys. In the same email ask: can one provider register many businesses' devices under one device model? Is there a way for buyers to check supplier invoices in bulk? How long does VFD onboarding take?
2. **Implement only reproducible protocol vectors** from sections 11 to 13. Ask ZIMRA for a complete signing/hash test vector and resolve the fiscal-day counter-order discrepancy before implementing those parts.
3. **Check licences** of the open-source ZIMRA libraries you may reuse.
4. **Pick hosting** for the API and worker, and confirm Neon's cold-start and connection behaviour.
5. **Start customer interviews.** Aim for 15 to 20 over the first three weeks, using the earlier question list.

## 4. Build plan

| Weeks | Focus | What gets built | Exit test |
| --- | --- | --- | --- |
| 1 to 2 | ZIMRA client | Repo and CI. A standalone `fdms` module: CSR and certificate, device registration, mutual TLS, `getConfig` and `ping`. Receipt signing/hash and QR-data derivation wait for corrected reproducible ZIMRA examples; test the verified receipt-string, QR URL and verification-code examples in isolation | On ZIMRA's **test** environment: register a device, open a day, send one valid receipt, close the day |
| 3 to 4 | Core engine | Database tables. Worker with per-device locking, counters, previous-hash chain, ordered submit, retries, idempotency by invoice number, daily open and close scheduler, credit and debit notes | Two full fiscal days with hundreds of receipts, including a forced timeout and duplicate submit, a credit note, and a clean close each day |
| 5 | Public API | FastAPI: auth, device endpoints, receipt create and read, fiscal day endpoints, fiscal rule validation before signing | A small script written like a vendor's POS integrates end to end |
| 6 | Failure handling | Grey and Red triage with suggested fixes, certificate renewal, alert rules, email alerts, manual close guidance | Deliberate Red receipt, Grey gap and near-expired certificate are all caught, shown and recoverable |
| 7 | Visibility and tooling | Next.js dashboard (devices, health, receipts with errors, alerts). Sandbox simulator. TypeScript and Python clients | A vendor can sign up on the sandbox and send test receipts using only the docs |
| 8 | Hardening and design partners | Security review of key handling, key backup and restore test, load test, API docs. Onboard 2 or 3 design-partner vendors on the test environment | A partner sends real-shaped traffic for several days with no stuck day. First live device only if ZIMRA approves |

## 5. Gates

Stop and decide at each gate. Do not slide past one.

- **Gate A, end of week 2: the protocol works.** A test device registers, sends a valid receipt and closes a day. Signing/hash remain blocked until the PDF example inconsistencies are resolved and ZIMRA test access validates the implementation; do not mark this gate complete without that test.
- **Gate B, end of week 4: the core is reliable.** Two clean days under failure tests. If receipts duplicate, skip numbers, or a day sticks, fix that before adding features.
- **Gate C, end of week 8: someone else can use it.** At least one design partner has run it for several days without help from you. If none will, the problem is the product or the offer, not the code.
- **Market gate, by week 3:** continue only if at least 5 of the 15 to 20 people interviewed describe a recent fiscal problem that cost them money or days, and say they would pay about the price points in the report. Otherwise rethink the product or stop. Treat this as a decision rule, not a measured threshold.

## 6. MVP is done when

- Registering a test and a live device takes minutes, not a support call.
- Receipts, credit notes and debit notes go through with correct numbers, hashes and counters.
- Fiscal days open and close by themselves.
- A repeated request never creates a second receipt.
- Red and Grey receipts, expiring certificates and failed closes raise alerts with a fix.
- Private keys are encrypted, never logged and never returned by any API, and a restore from backup has been tested.
- A vendor can integrate from the docs and sandbox alone.

## 7. Out of scope for the MVP

- Our own POS or accounting software.
- Hardware devices and ZIMRA's Offline operating mode (batch file upload).
- Buyer-side checking of supplier invoices.
- Fuel fiscal devices.
- Customer-held keys, and hardware security modules.
- WhatsApp alerts (email first).
- Multi-region hosting, billing and self-service sign-up. Invoice manually at first.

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
| ZIMRA is slow to issue test access or activation keys | Weeks 1 to 2 slip | Ask on day one and follow up often. Build unit tests against the spec's examples meanwhile |
| ZIMRA does not allow one provider to register many businesses' devices | The gateway model needs a new shape, for example one registration per vendor | Get the answer in writing in week 0. Have a fallback design ready |
| Signing or hash code is wrong | Receipts rejected, days stuck | Unit-test the section 13 field order and decimal formatting, then test every rule on ZIMRA's test environment |
| ZIMRA's test or live service is unstable | Flaky tests, delays | ZIMRA's own strategic plan lists FDMS glitches as a taxpayer problem. Add retries and keep a simulator for our own tests |
| Key theft | Fake receipts under a customer's identity | Encryption, audit log, least access, and a security review in week 8 |
| Free hosting limits or cold starts | A missed day open or close | Run the worker on an always-on host. Verify Neon behaviour for the worker |
| Reused open-source code is flawed or has a restrictive licence | Bugs or legal trouble | Review against the spec, and check the licence before using any |
| Not enough customer demand | Product nobody pays for | Interview from week 0 and use the market gate |
| Data-protection rules for holding keys and buyer details | Legal exposure | Get legal advice before real customers |

## 10. Weekly routine

- Monday: pick the week's exit test and write it down.
- Friday: run the exit test live. Record what passed, what failed, and what changed in the design docs.
- Update the four design documents when reality differs from them. They are working notes.
- Keep a short log of every ZIMRA error you hit and what fixed it. It becomes your best documentation.

## 11. Open decisions

1. Team size and who owns customer conversations.
2. Hosting platform and region for API and worker.
3. Corrected signing/hash test vectors and fiscal-day counter ordering from ZIMRA.
4. Whether to reuse an open-source ZIMRA library or write our own client.
5. First design-partner vendors.
6. Pricing to test with the first partners (the report suggests about US$99 a month per vendor plus US$3 to 8 per device a month, as a guess).
