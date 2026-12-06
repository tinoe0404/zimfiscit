# System Design: Fiscal Gateway MVP

Status: draft v0.3, 6 December 2026
Scope: a business-facing fiscalization platform with a dashboard and business-scoped POS/ERP API integrations.

## 1. What is verified and what is assumed

- **Verified (ZIMRA Gateway API spec v7.2, sections 1 to 10 read):** device registration, mutual TLS, fiscal day lifecycle, receipt validation colours, offline file mode, error codes, counters, device requirements.
- **Read and visually checked against the PDF:** spec sections 11 to 13 cover QR construction, CSR/certificate examples and receipt/fiscal-day signing rules. Their worked examples contain unresolved inconsistencies; no signing or hash implementation is verified.
- **Assumed:** the stack, hosting, queue behaviour, alert channels and all timings below. Marked **[assumption]**.
- **Product decision:** one business per account, with multiple fiscal devices. POS/ERP integrations act for that business using credentials scoped to it.
- **Selected and implemented:** Google OAuth through Auth.js (NextAuth) for dashboard sign-in, with a Next.js BFF between the browser and FastAPI. The BFF mints a short-lived service JWT whose subject is resolved to a business server-side. MVP account provisioning is operator-assisted: one Google account maps to one business. Multiple human users per business and staff roles remain out of scope. See `DASHBOARD_AUTH.md`.

## 2. MVP goals and non-goals

Goals
- A business account holder can create an invoice in the dashboard or connect a POS/ERP integration scoped to that business.
- Turn a validated invoice into a ZIMRA fiscal receipt with QR and verification code, once the protocol is verified.
- Never break the receipt chain. Never lose or duplicate a receipt.
- Open and close fiscal days automatically.
- Tell the business account holder early when something is about to go wrong, and how to fix it.

Non-goals for the MVP
- A full POS, inventory, accounting or stock-management product. The dashboard includes only the invoice-entry workflow needed to fiscalize a sale.
- Hardware devices, or ZIMRA's Offline operating mode (batch file upload).
- Buyer-side invoice checking.
- Fuel fiscal devices (SI 88 of 2026).
- Customer-held keys (the schema leaves room for them).

## 3. Components

```
 Business account holder        POS / ERP integration
        | Auth.js session                | business API key
        v                                |
 +-------------+                         |
 | Dashboard   |                         |
 | (Next.js)   |                         |
 +------+------+                         |
        |                                 |
        v                                 |
 +-------------+                          |
 | BFF         |                          |
 | (Next.js)   |                          |
 +------+------+                          |
        +----------------+----------------+
                         v
                  +-------------+      +--------------------+
                  | API         | ---> | Postgres           |
                  | (FastAPI)   |      | (Neon)             |
                  +-------------+      +---------+----------+
                                                ^
                                                |
                                      +---------+----------+
                                      | Worker             | --mTLS--> ZIMRA FDMS
                                      | signer, scheduler  |
                                      +---------+----------+
                                                |
                                                v
                                         Alerts (email)
```

| Component | Tech | Responsibility |
| --- | --- | --- |
| API | Python, FastAPI | Auth, validate invoices, store them, return receipt data, expose status |
| Worker | Python | Sign receipts, call ZIMRA, run fiscal day scheduler, retries, alert checks |
| Database | Postgres (Neon, direct connection for the worker) | Source of truth for devices, days, receipts, queue state, audit |
| Dashboard | Next.js on Vercel **[assumption]** | Google OAuth sign-in via Auth.js; business profile, invoice entry, devices, receipt errors, alerts, integration settings |
| BFF | Next.js server-side route handlers | Validate the Auth.js session, resolve its Google subject to a business, and call FastAPI without exposing service credentials to the browser |
| Secrets | Host secret manager **[assumption]** | Master key that encrypts device private keys |

API and worker are separate processes from one codebase. Only the worker holds decrypted keys and talks to ZIMRA.

## 4. Tenant and data hierarchy

Business account (one taxpayer) → Device (one registered fiscal device, one certificate, one fiscal day sequence).

- A business is the tenant boundary. A business account can own multiple devices.
- A dashboard session or API key resolves to one business on the server. Callers cannot select a different business by supplying a `business_id`.
- The dashboard browser reaches FastAPI only through the BFF. The BFF-to-API trust mechanism and Google-subject-to-business mapping are implemented. The browser never holds a business API key or the BFF signing secret.
- Live dashboard access is read-only except alert acknowledge/resolve. Other write workflows stay local-demo-only until their production forms and APIs are implemented.
- A POS/ERP provider is an integration client, not a tenant. Its credential is issued for the business that authorized it.
- Every ZIMRA call is made for one `deviceID` with that device's certificate.
- Counters, the hash chain and fiscal days are all per device.
- Detailed tables go in `DATABASE_DESIGN.md`.

## 5. Device onboarding

1. The business registers the device on ZIMRA's portal and receives a device ID and an 8-character activation key. (Spec 2.1.)
2. The business account holder enters the device ID, activation key and serial number in the dashboard, or an authorized business integration submits them.
3. We call `verifyTaxpayerInformation` so the account holder can confirm the taxpayer. (No certificate needed.)
4. The worker generates a key pair (ECDSA P-256, ZIMRA's first preference) and a certificate signing request. The subject common name must be `ZIMRA-<serial>-<10-digit zero-padded device ID>`, and any other subject fields must be C=ZW, O=Zimbabwe Revenue Authority, S=Zimbabwe, or registration is rejected.
5. We call `registerDevice` and store the certificate. The private key is encrypted before storage (section 9).
6. We call `getConfig` and store: taxpayer name and TIN, VAT number, branch details, operating mode, maximum fiscal day hours, day-end notification hours, applicable taxes, certificate expiry, QR base URL.

Every request carries `DeviceModelName` and `DeviceModelVersionNo`, which must be registered with ZIMRA. Unregistered or blacklisted models are rejected (DEV06, DEV04). **Whether the registered platform model can serve devices for multiple taxpayer accounts remains an external ZIMRA question.**

## 6. Receipt flow

```
POST /v1/devices/{device_id}/receipts  (idempotency key = invoiceNo)
  1. The dashboard or business-scoped integration submits a complete invoice; the API validates it against our rules (section 7).
  2. API stores the request, status = queued, returns 202 or waits up to a short limit for the result.
  3. Worker takes the next job for that device (one at a time per device).
  4. Inside one database transaction with the device row locked:
       - check the fiscal day is open
       - assign receiptCounter and receiptGlobalNo
       - take the previous receipt's hash
       - build the receipt, compute hash, sign with the device key
       - save status = signed
  5. Worker submits to ZIMRA (submitReceipt) in ascending global number order.
  6. On success: save the FDMS receiptID, server signature, validation colour. Status = accepted.
  7. API/webhook returns verified receipt data and the FDMS receipt ID.
```

Rules this follows from the spec
- Receipts are sent one by one in ascending `receiptGlobalNo`, with none skipped. If a submit fails, fix and repeat it; later receipts wait.
- `receiptCounter` starts at 1 each fiscal day. `receiptGlobalNo` keeps counting across days.
- `invoiceNo` must be unique per taxpayer (RCPT013), so use it as the idempotency key.
- Resending the same receipt (same device, global number, hash) is safe: ZIMRA returns the original acknowledgement. Use this to recover from timeouts.
- Receipt dates must not run backwards or into the future beyond ZIMRA's allowed difference.
- Timestamps are Zimbabwe local time without a zone.

Sync or async **[assumption]**: decide after measuring ZIMRA latency. Do not promise that a receipt is valid to print before the required signing behavior and the accepted/printable status are verified with ZIMRA.

## 7. Invoice validation before signing

Reject early, because Red errors stop the fiscal day closing. Check at least:

- At least one line, one tax line and one payment line.
- Line total = price × quantity. Receipt total = sum of lines (tax-inclusive) or lines plus tax (tax-exclusive). Total = sum of tax-table sales = sum of payments.
- Tax amount formula as in the spec, and tax ID and percent match `getConfig`.
- No VAT line if the taxpayer is not a VAT payer.
- HS code on every line for VAT payers (8 digits on zero-rated and exempt lines, 4 or 8 otherwise).
- If buyer data is sent, buyer name and TIN are both required.
- Credit/debit notes: reference an existing receipt issued within 12 months, same currency, same tax lines only, total not above the original, notes text present.
- Amounts rejected if floats carry rounding errors. Use decimal arithmetic everywhere.

## 8. Fiscal day management

States: Closed → Opened → CloseInitiated → Closed, or CloseFailed (then resubmit).

Scheduler
- Before opening: call `getConfig` and `getStatus` to reconcile with ZIMRA's state. ZIMRA is the source of truth.
- Open at a per-device time **[assumption: default 05:00 local]**. Opening needs the previous day to be closed.
- Close before the maximum day length from `getConfig`. After that length the device must stop issuing receipts. Warn the business account holder at the day-end notification hours.
- Closing needs a connection. It sends fiscal counters and a signed day report. A Grey or Red receipt in the day makes ZIMRA refuse the close.
- If the close fails, correct and resubmit (no limit). If it cannot be fixed, ZIMRA's public portal or a ZIMRA officer can close it manually. The dashboard shows these steps.
- Call `ping` at the interval ZIMRA returns.

Fiscal counters kept per device per day: sales, sales tax, credit notes, credit note tax, debit notes, debit note tax, and balance by payment type, each by currency and tax.

## 9. Keys and security

- **Decision (MVP):** we hold device private keys, encrypted. Reason: automatic day close, retries and renewal must sign with no person present.
- Envelope encryption: each device key is encrypted with a data key, which is encrypted by a master key held in the host's secret manager, not in the database. **[assumption]**
- Only the worker's signing module decrypts keys, in memory, only to sign. Never log, export or return keys.
- Database stores a `key_reference`, not the key, so a customer-held key or HSM can be added later.
- Renew certificates automatically, starting 30 days before expiry (spec recommends a month). After expiry every call fails.
- Integration API keys are business-scoped and hashed in the database; device-scoped keys may further restrict access. Never allow one key to read another business's data.
- Audit log of every signing and key access.
- Back up encrypted keys and test a restore. A lost key means re-registering the device.
- Check Zimbabwe data-protection rules for holding keys for others before real customers.

## 10. Error handling

| Situation | What we do |
| --- | --- |
| 500/502/timeout from ZIMRA | Retry with backoff, keep order, alert after N minutes **[assumption]** |
| 401 from ZIMRA | Check certificate expiry or revocation, alert, stop that device's queue |
| 422 with DEV01 | Device blocked or in Offline mode, alert, stop that device's queue |
| Receipt accepted but Grey | A previous receipt is missing from ZIMRA's chain; resend missing receipts in order |
| Receipt accepted but Red | Show the rule code (for example RCPT026 wrong tax amount) with a plain-language fix; corrections go through a credit note |
| Receipt Yellow | Log it; it does not block close |
| Day close failed | Show the error code, resubmit; if stuck, show manual close steps |
| Our server down | The integration retries with the same idempotency key; no duplicates |

## 11. Monitoring and alerts

Check every minute **[assumption]**; alert by email first, WhatsApp later.
- Certificate expires within 30 days, or has expired.
- Fiscal day open longer than the day-end notification threshold.
- Day not opened by the expected time.
- Close failed.
- Queue behind by more than a set number of receipts or minutes.
- Grey or Red receipts present.
- Ping failures.

## 12. Deployment

- Containers for API and worker on a small container host or VPS **[assumption, not chosen]**. Do not use a functions-only platform for the worker.
- Postgres on Neon. The worker uses the direct (non-pooled) connection if the queue relies on advisory locks. Check cold-start behaviour before real customers.
- Dashboard on Vercel's free tier.
- Two environments from day one: ZIMRA test (`fdmsapitest.zimra.co.zw`) and production (`fdmsapi.zimra.co.zw`), chosen per device.
- One worker replica to start. Per-device locking in the database keeps replicas safe later.

## 13. Testing

Run against ZIMRA's test environment, and build our own simulator for POS/ERP integrations that copies ZIMRA's colours and error codes.

Scenarios to pass before any customer:
- Register, config, open day, one valid receipt, close day.
- Many receipts across two days, with global number continuing.
- Duplicate submit after a simulated timeout.
- Deliberate Red receipt, then fix via credit note and close.
- Gap in the chain (Grey), then recover.
- Credit note over the original amount.
- Certificate renewal.
- Day close with an internet break in the middle.

## 14. Open decisions

1. Written ZIMRA answer on multi-tenant device model registration.
2. Hosting platform for API and worker.
3. Alert channel provider for WhatsApp.
4. Whether to reuse an open-source library (check licence, read its signing code against the spec) or write the ZIMRA client ourselves. The ZIMRA client should live in its own module with no web code.
5. Sync or async response time limit for `POST /v1/receipts`.
6. Data-protection review for key custody.

## 15. Next documents

`DATABASE_DESIGN.md`, `API_SPEC.md`, `ROADMAP.md`.
