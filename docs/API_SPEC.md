# API Spec: Fiscal Gateway MVP

Status: draft v0.5, 6 December 2026. The mock-dashboard walkthrough and MVP UI contract decisions below are approved; dashboard read integration and the auth/BFF boundary are implemented. ZIMRA protocol vectors and test access remain blockers.
Follows `SYSTEM_DESIGN.md` and `DATABASE_DESIGN.md`.

## 1. What is verified and what is assumed

- **Verified (ZIMRA Gateway API spec v7.2, sections 1 to 10):** the receipt, buyer, line, tax and payment fields, the validation rule codes and the fiscal day states this API maps to.
- **Verified:** spec sections 11 to 13 define QR construction, CSR/certificate requirements and receipt/fiscal-day signing rules.
- **Assumed:** URL layout, field names that are ours, timeouts, rate limits, webhook design. Marked **[assumption]**.

## 2. Conventions

- Base URL **[assumption]**: `https://api.<our-domain>/api/v1`. JSON only. HTTPS only.
- Field names: `snake_case`. Amounts are **strings** with a decimal point (`"28.75"`), never JSON floats, so no rounding errors.
- Dates we send back: ISO 8601 UTC. Dates tied to ZIMRA (`receipt_date`, fiscal day times) are Zimbabwe local time with no zone, as ZIMRA stores them, and are named `*_local`.
- Currency: ISO 4217 (`USD`, `ZWG`).
- IDs: our IDs are UUIDs. ZIMRA's IDs are returned as `zimra_*` fields.
- Pagination: `?limit=50&cursor=...`, newest first. Maximum limit 100 **[assumption]**.

## 3. Authentication

- Dashboard sign-in uses email/password credentials verified by FastAPI. `DASHBOARD_SESSION_SECRET` signs the HttpOnly dashboard session cookie; `DASHBOARD_BFF_SECRET` authenticates the BFF to FastAPI and the login call. Local development without those settings runs an explicitly labeled mock-data demo and is not an authenticated principal.
- The browser holds only the signed dashboard session cookie; it never receives backend service credentials or business API keys.
- The session subject is the internal account UUID (`accounts.id`); it is not itself authorization.
- Dashboard requests to FastAPI go through a Next.js backend-for-frontend (BFF). Dashboard sign-in calls `POST /api/v1/dashboard-auth/login` with the server-only `X-Dashboard-BFF-Secret` header; each BFF data route validates the dashboard session, then mints a 60-second HS256 service JWT with `iss=zimfiscit-dashboard`, `aud=zimfiscit-api`, and `token_use=dashboard_bff`, signed with `DASHBOARD_BFF_SECRET`. FastAPI verifies those claims and resolves the subject to one business through `accounts.id`. Unknown subjects receive `401`; the BFF presents that to the browser as a business-access error. Callers cannot select a tenant.
- Live dashboard mode allows alert acknowledge/resolve, API-key management, and queue-only receipt intake. The BFF exposes dashboard reads (`/api/dashboard`, `/api/receipts`, `/api/receipts/{receiptId}`, `/api/devices/[deviceId]`, `/api/fiscal-days`, `/api/alerts`), alert actions (`/api/alerts/{alertId}`), API-key management (`/api/api-keys`, `/api/api-keys/{apiKeyId}`), and receipt intake (`POST /api/receipts`); local demo mode never reaches the backend. Receipt intake stores a queued record only and does not sign or submit to ZIMRA.
- Account provisioning is operator-assisted in the MVP: create the business and a dashboard account with the `zimfiscit-account` CLI. There is no self-service sign-up or in-app account creation. One login account maps to one business; multiple human users per business are deferred. See `DASHBOARD_AUTH.md`.
- POS/ERP integrations use `Authorization: Bearer <business_api_key>`. Each key is associated with exactly one business; a device-scoped key may be restricted to one device.
- Keys are shown once on creation and stored hashed.
- The authenticated dashboard account or API key determines business scope. Do not accept `business_id` from a caller to select a tenant. Wrong or foreign resource IDs return `404`, not `403`, so IDs cannot be probed.
- The initial human actor is the business account holder. Staff users and roles are outside the MVP until confirmed.
- API-key management is available only in the authenticated dashboard: `GET /api-keys`, `POST /api-keys`, and `DELETE /api-keys/{id}` (revoke). The request never accepts a business ID; new keys inherit the session's business scope.
- Protected reads accept business-scoped bearer keys, device-scoped bearer keys
  where the route supports them, or a dashboard BFF token. Device-scoped keys
  cannot read the account-wide business profile.

## 4. Errors

Format follows RFC 7807, the same style ZIMRA uses:

```json
{
  "type": "https://docs.<our-domain>/errors/invalid-receipt",
  "title": "Receipt total does not match the lines",
  "status": 422,
  "code": "RECEIPT_TOTAL_MISMATCH",
  "zimra_rule": "RCPT019",
  "field": "lines",
  "detail": "Sum of line totals is 28.75 but receipt total is 29.00."
}
```

| Status | Meaning |
| --- | --- |
| 400 | Malformed JSON or missing required field |
| 401 | Missing or invalid dashboard session or API key |
| 404 | Not found, or not yours |
| 409 | Invoice number reused with a different body; or an action not allowed in the current state |
| 422 | Valid JSON that breaks a fiscal rule. `zimra_rule` names the ZIMRA rule where one applies |
| 429 | Rate limit **[assumption]** |
| 503 | We cannot accept work right now. Retry with the same idempotency key |

We reject at our door whatever ZIMRA would mark **Red**, because a Red receipt stops the fiscal day from closing.

## 5. Idempotency

`invoice_no` is the idempotency key, because ZIMRA requires it to be unique per taxpayer (RCPT013).

- Same `invoice_no` + same body → we return the stored receipt. No new number is used.
- Same `invoice_no` + different body → `409`.
- This makes it safe for the business's POS/ERP integration to retry after a timeout or crash.

## 6. Devices

### Create and register a device
`POST /devices`

```json
{
  "environment": "test",
  "zimra_device_id": 1234567,
  "serial_no": "SN-001",
  "activation_key": "AB12CD34",
  "name": "Harare CBD counter",
  "branch": "Harare CBD",
  "day_open_time_local": "05:00"
}
```

Steps we run: `verifyTaxpayerInformation`, key and CSR creation, `registerDevice`, `getConfig`. `environment`, `zimra_device_id`, `serial_no`, `activation_key`, and `branch` are required. `name` and `day_open_time_local` are optional, defaulting to the serial number and `05:00`. The activation key is not stored after use.

`POST /devices/verify` is the production pre-registration step and uses only the ZIMRA details needed for taxpayer verification:

```json
{
  "environment": "test",
  "zimra_device_id": 1234567,
  "activation_key": "AB12CD34"
}
```

It must not create a device, keypair, CSR, or stored registration state. The account holder confirms the returned taxpayer before calling `POST /devices`.

Response `201`:

```json
{
  "id": "dev_...",
  "status": "active",
  "zimra_device_id": 1234567,
  "taxpayer": { "name": "ACME Pharmacy", "tin": "1234567890", "vat_number": "123456789" },
  "branch": { "name": "Harare CBD", "address": { "province": "", "city": "", "street": "", "house_no": "" } },
  "operating_mode": "Online",
  "day_max_hrs": 24,
  "certificate_valid_till": "2027-12-01",
  "taxes": [ { "tax_id": 1, "tax_name": "Standard rated 15.5%", "tax_percent": "15.50", "valid_from": "2026-01-01" } ]
}
```

Provide a **dry-run** option: `POST /devices/verify` returns taxpayer details so the business account holder can confirm the right taxpayer before registering. (Maps to `verifyTaxpayerInformation`.)

Errors: `DEVICE_ACTIVATION_KEY_INVALID` (ZIMRA DEV02), `DEVICE_CSR_INVALID` (DEV03), `DEVICE_MODEL_NOT_REGISTERED` (DEV06), `DEVICE_MODEL_BLACKLISTED` (DEV04), `TAXPAYER_NOT_ACTIVE` (DEV05).

### Other device endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /business` | Get the authenticated business profile and taxpayer configuration |
| `GET /devices` | List devices in the authenticated business; filter by `status` and `q` **[assumption]** |
| `GET /devices/{id}` | One device with live health (section 10) |
| `POST /devices/{id}/sync-config` | Re-run `getConfig` (needed when the taxpayer gets a VAT number, or rates change) |
| `POST /devices/{id}/renew-certificate` | Renew now. Runs automatically 30 days before expiry **[assumption]** |
| `PATCH /devices/{id}` | Change `day_open_time_local`, alert contacts |

`GET /business` currently returns `{ "id", "name", "tin", "vat_number" }`.
The business is selected only from the authenticated API key; request-supplied
business IDs are ignored.

`GET /devices` and `GET /devices/{id}` return persisted device configuration
and the latest stored `last_ping_at` and `config_synced_at` timestamps. They do
not make live FDMS health calls. Business-scoped keys see only their business's
devices; device-scoped keys see only their assigned device. A foreign or
inaccessible device returns `404`.

## 7. Receipts

### Create a receipt
`POST /devices/{device_id}/receipts`

```json
{
  "type": "FiscalInvoice",
  "invoice_no": "INV-2026-001256",
  "currency": "USD",
  "prices_include_tax": true,
  "receipt_date_local": "2026-12-04T10:15:00",
  "lines": [
    {
      "type": "Sale",
      "hs_code": "30049099",
      "name": "Paracetamol 500mg x24",
      "quantity": "2",
      "unit_price": "3.00",
      "total": "6.00",
      "tax_id": 1
    }
  ],
  "taxes": [
    {
      "tax_id": 1,
      "tax_amount": "0.81",
      "sales_amount_with_tax": "6.00"
    }
  ],
  "payments": [ { "method": "Cash", "amount": "6.00" } ],
  "buyer": {
    "register_name": "Company ABC Ltd",
    "trade_name": "ABC Store",
    "tin": "1987012311",
    "vat_number": "198701211",
    "address": { "province": "Harare", "city": "Harare", "street": "12 Example St", "house_no": "12" },
    "contacts": { "email": "accounts@example.com", "phone": "+263..." }
  },
  "notes": null,
  "print_form": "Receipt48"
}
```

Field notes (all from ZIMRA's receipt model):
- `type`: `FiscalInvoice`, `CreditNote`, `DebitNote`.
- `receipt_date_local` is optional; we use the server's Zimbabwe time if absent. It cannot run backwards from the last receipt or beyond the allowed future difference.
- `hs_code`: required for VAT-registered businesses. 8 digits on zero-rated or exempt lines, 4 or 8 otherwise.
- `buyer`: optional. If sent, `register_name` and `tin` are both required (RCPT043). `vat_number` is optional.
- `tax_id` must match a rate from the device's `taxes`. Our `tax_code` letter (A, B, C) is filled in for you **[assumption]**.
- `type: Discount` lines carry a negative price.
- `payments[].method`: `Cash`, `Card`, `MobileWallet`, `Coupon`, `Credit`, `BankTransfer`, `Other`. For cash, send the amount without change given.
- We compute tax amounts and the tax table from the lines and return the result. If an integration also sends `taxes`, we compare and reject on mismatch (RCPT026, RCPT027).
- **Queue-only implementation caveat:** the receipt intake endpoint accepts
  `taxes` with `tax_id`, `tax_amount`, and `sales_amount_with_tax`. Tax code
  and percentage are resolved from the device configuration; if supplied, they
  must match. The receipt total is derived from the tax summary. If `taxes` is
  omitted, the server derives zero-tax summaries only for unambiguous
  zero/exempt cases (configured tax percent is `0` or `null`) when prices
  include tax; non-zero tax rates return `TAX_CALCULATION_REQUIRED` until
  verified ZIMRA tax calculation is available. This does not sign or submit the
  receipt.

**Credit and debit notes** add:

```json
"credit_debit_ref": { "receipt_id": "rec_..." },
"notes": "Customer returned 1 unit"
```

or `{ "zimra_receipt_id": 99887766 }`, or `{ "device_id": ..., "receipt_global_no": ..., "fiscal_day_no": ... }`. `notes` is mandatory. The original must be on FDMS, no older than 12 months, in the same currency, with only tax lines the original used, and total credit must not exceed the original.

The current queue-only handler resolves `receipt_id` as an internal UUID or
accepts `zimra_receipt_id`; the composite device/global/day reference is not
implemented yet.

**Response timing [assumption]:** after verified signing and FDMS integration,
we expect to wait up to 5 seconds for ZIMRA's answer.
- Accepted in time → `201` with `status: "accepted"`.
- Signed but ZIMRA not answered yet → `202` with `status: "signed"`. The receipt is numbered and signed, so it can be printed. FDMS acceptance follows, and a webhook confirms it.
- Send `Prefer: respond-async` to always get `202` straight after signing.

The eventual MVP uses the default synchronous wait only. The dashboard and
integrations will receive the complete synchronous result or a safe timeout;
`Prefer: respond-async` and client-observed `202` responses remain deferred
until ZIMRA latency and print-signing behavior are proven.

**Current implementation:** `POST /devices/{device_id}/receipts` is intake
only. It persists and numbers the validated request, returning `202` with
`status: "queued"` (or a replay of the current status). It does not sign,
submit, or make a receipt printable. A missing `receipt_date_local` uses
Zimbabwe local time; retries with that field omitted remain idempotent.

Response:

```json
{
  "id": "rec_...",
  "status": "accepted",
  "type": "FiscalInvoice",
  "invoice_no": "INV-2026-001256",
  "device_id": "dev_...",
  "fiscal_day_no": 45,
  "receipt_counter": 7,
  "receipt_global_no": 1112,
  "receipt_date_local": "2026-12-04T10:15:00",
  "currency": "USD",
  "total": "6.00",
  "taxes": [ { "tax_id": 1, "tax_percent": "15.50", "tax_amount": "0.81", "sales_amount_with_tax": "6.00" } ],
  "verification_code": "4C8B-E276-6333-0417",
  "qr_data": "<per ZIMRA spec section 11>",
  "qr_url": "<base URL from getConfig + data>",
  "fdms": {
    "receipt_id": 123456789,
    "server_date": "2026-12-04T08:15:02Z",
    "validation_color": "Green",
    "validation_errors": []
  },
  "created_at": "2026-12-04T08:15:01Z"
}
```

`verification_code` and `qr_data` follow spec section 11:
- `verification_code` is the receipt QR data formatted as groups of four hexadecimal characters separated by `-`.
- ZIMRA defines `qr_data` as the first 16 characters of the MD5 of the hexadecimal `ReceiptDeviceSignature`, but its examples do not include the input signature needed to reproduce this derivation. Do not claim this calculation is verified until a complete test vector is available.
- Zero-pad the 10-digit device ID and 10-digit global receipt number.
- The QR URL is `qrUrl + deviceID + ddMMyyyy + receiptGlobalNo + qrData`, with `/` appended to `qrUrl` first.

The published receipt concatenation strings and SHA-256 outputs in section 13.2.1 do not match when checked against the PDF examples (page 73). Receipt hashes and signatures remain unverified and must not be sent to FDMS until ZIMRA supplies a reproducible test vector.

### Other receipt endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /receipts/{id}` | One receipt, including FDMS result |
| `GET /receipts` | Account-wide receipt list, newest first; filter by `device_id`, `fiscal_day_no`, `status`, `validation_color`, `invoice_no`, and `q` **[assumption]** |
| `GET /devices/{id}/receipts` | List; filter by `fiscal_day_no`, `status`, `validation_color`, `invoice_no` |
| `GET /receipts/{id}/render?form=Receipt48` | Printable view as text or PDF, with QR **[assumption]** |
| `POST /receipts/{id}/retry` | Re-submit a receipt stuck in `signed` or `failed`. Safe to repeat; ZIMRA returns the original acknowledgement for a duplicate |

Receipts cannot be edited or deleted. To correct one, issue a credit note, then a new invoice.

`GET /receipts` returns `{ "items": [...], "next_cursor": "..." }`, ordered
newest first. It accepts `limit` (default 50, maximum 100), `cursor`, and the
filters in the table above. Receipt totals and all line, tax, and payment
amounts are JSON strings. `GET /receipts/{id}` includes the normalized lines,
taxes, payments, and FDMS acknowledgement when one exists. Neither endpoint
returns device private keys, signatures, or signing payloads, and a `queued`
receipt is not represented as FDMS-accepted.

## 8. Fiscal days

Days open and close automatically. These endpoints let the business account holder or its authorized integration see state and act when needed.

| Method and path | Purpose |
| --- | --- |
| `GET /fiscal-days` | Account-wide fiscal-day history, newest first; filter by `device_id` and `status` **[assumption]** |
| `GET /devices/{id}/fiscal-day` | Current day: number, status, opened time, hours left before the maximum, receipt count, any Red or Grey count |
| `GET /devices/{id}/fiscal-days` | History |
| `GET /fiscal-days/{id}/counters` | Fiscal counters for that day |
| `POST /devices/{id}/fiscal-day/open` | Open now, if the previous day is closed |
| `POST /devices/{id}/fiscal-day/close` | Start close now |

`GET /devices/{id}/fiscal-day` returns the latest stored fiscal day for the
authorized device, including its receipt count and Red/Grey counts.
`hours_left` is calculated from `opened_at_local` and the stored
`day_max_hrs`; it is `null` when the day is not open or either value is
unavailable. The endpoint returns `404` when the device is inaccessible or no
fiscal day has been recorded.

`GET /fiscal-days/{id}/counters` returns stored counters only when the fiscal
day belongs to the authenticated business and is within the API key's device
scope. `GET /fiscal-days` supports `device_id` and `status` filters;
`GET /devices/{id}/fiscal-days` supports `status`. Both history routes use
`limit`/`cursor` pagination, newest first, and return the same summary items as
the current-day route. All fiscal-day summary/history and counter responses
set `counters_provisional: true`: these are local projections, not
FDMS-reconciled or signed values. Open/close actions and counter reconciliation
are not implemented.

Day status values: `Opened`, `CloseInitiated`, `Closed`, `CloseFailed`.

Close errors we return: `DAY_HAS_GREY_RECEIPTS`, `DAY_HAS_RED_RECEIPTS`, `DAY_COUNTERS_MISMATCH`, `DAY_BAD_CERTIFICATE_SIGNATURE`. When a day cannot be closed automatically, the response includes `manual_close_steps` explaining that the supplier can close it in ZIMRA's public portal or a ZIMRA officer can. If a day is past its maximum length, new receipts return `409` `FISCAL_DAY_EXPIRED`.

Successful close: `200` with `{ "id": "...", "status": "Closed", "closed_at": "..." }`.
Initiated close: `202` with `{ "id": "...", "status": "CloseInitiated" }`.
Failed close: `409` or `422` with `status: "CloseFailed"` in the problem response `extensions` object and `manual_close_steps` when applicable. The dashboard must keep the day visible as failed and offer retry or recovery; it must not show it as `Closing` or `Closed`.

## 9. Webhooks

`POST /webhook-endpoints` with `{ "url": "...", "events": ["receipt.accepted", ...] }`. The signing secret is returned once.

Events:
- `receipt.accepted`, `receipt.rejected`, `receipt.invalid` (Red or Grey)
- `fiscal_day.opened`, `fiscal_day.closed`, `fiscal_day.close_failed`
- `device.certificate_expiring`, `device.certificate_renewed`, `device.blocked`
- `alert.opened`, `alert.resolved`

Each delivery carries a signature header (`X-Signature`, HMAC-SHA256 of the body with the endpoint secret **[assumption]**) and an event ID so the integration can ignore duplicates. Failed deliveries retry with backoff. Endpoints are owned by one business.

## 10. Health and alerts

`GET /devices/{id}/health`:

```json
{
  "status": "warning",
  "certificate_valid_till": "2026-12-20",
  "days_until_certificate_expiry": 16,
  "fiscal_day": { "no": 45, "status": "Opened", "hours_left": 6.5 },
  "queue": { "waiting": 0, "oldest_waiting_seconds": null },
  "red_receipts": 0,
  "grey_receipts": 0,
  "last_ping_at": "2026-12-04T08:10:00Z",
  "open_alerts": [ { "type": "certificate_expiring", "severity": "warning", "opened_at": "2026-12-04T06:00:00Z" } ]
}
```

Canonical device health values are `online`, `attention`, and `offline`. Map them to the dashboard as:

- `online` → `Online`
- `attention` → `Attention`
- `offline` → `Offline`

The lifecycle and health values are independent: an active registered device can be `offline`; a newly added or unverified demo device is not a production lifecycle state and is not returned until registration is verified.

`status: "online"` requires a successful recent ping or heartbeat. `status: "attention"` means the device is reachable but a block, unresolved Red/Grey receipt, close failure, queue, or certificate warning requires action. `status: "offline"` means no usable connection or heartbeat has been observed within the documented timeout. A stale health resource must remain stale and visibly timestamped; the dashboard must not silently replace it with mock or healthy data.

| Method and path | Purpose |
| --- | --- |
| `GET /alerts` | List, filter by `status`, `device_id`, `type` |
| `POST /alerts/{id}/acknowledge` | Mark seen |
| `POST /alerts/{id}/resolve` | Resolve an acknowledged alert |
| `GET /health` | Our own service status (public, no key) |

Alert types match the database design: certificate expiring or expired, day not opened, day too long, close failed, queue behind, Red receipt, Grey receipt, ping failed, device blocked.

Alert transitions follow the dashboard: `open` → `acknowledged` → `resolved`. Repeating the current transition returns the current resource; reversing a transition returns `409`.

The current alert API returns the alert ID, device ID, type, severity, status,
opened/acknowledged/resolved timestamps, and stored details. `GET /alerts` uses
`limit`/`cursor` pagination, newest first; a device-scoped key sees only its
assigned device. A requested device outside the key's scope returns `404`.
Acknowledging an open alert records `acknowledged_at`; resolving an
acknowledged alert records `resolved_at`. Repeated actions preserve the
original timestamp and return the current alert. Resolving an open alert or
acknowledging a resolved alert returns `409`. The backend has an internal
reconciliation service for stored blocked-device, failed-close, and accepted
Red/Grey receipt conditions. It is not an API route; the separate
`zimfiscit.alert_worker` process runs it periodically.
Outbound email/webhook delivery is not implemented.

## 11. Frontend-to-API mapping

Every dashboard request is scoped to the business resolved from the authenticated session or API key. The dashboard does not send `business_id` to choose a tenant. List requests use the account-scoped pagination and error conventions above; `q` searches only within that account.

| Approved screen or action | API contract |
| --- | --- |
| Overview | Read `/business`, `/devices`, `/receipts`, `/fiscal-days`, and `/alerts`; use device health/current-day resources where needed. The hourly sales chart is explicitly illustrative and is not an API requirement. |
| Business profile | Read `/business`; branch/device summaries come from the account's `/devices` list. |
| Device list and filters | Read `/devices`; `status` and `q` filters are account-scoped. |
| Device detail and recent activity | Read `/devices/{id}`, `/devices/{id}/health`, `/devices/{id}/fiscal-day`, and `/devices/{id}/receipts`. |
| Device onboarding | Verify taxpayer information with `POST /devices/verify`, then register with `POST /devices`. The current demo wizard is not a production request form; see the gaps below. |
| Receipt list, search, and status filter | Read `/receipts`; use `/devices/{id}/receipts` for device-specific activity and `/receipts/{id}` for detail. |
| Create a receipt | Submit to `POST /devices/{device_id}/receipts` only after the form captures the real receipt payload described in section 7. The current demo form is illustrative. |
| Fiscal-day list and actions | Read `/fiscal-days`; open and close through the device-scoped actions in section 8. |
| Alerts and actions | Read `/alerts`; acknowledge or resolve through the alert actions in section 10. |
| Settings and demo scenarios | No production API is implied. Preference toggles and scenario selection are local walkthrough examples only. |

### UI state mapping and integration gaps

- Device lifecycle (`active`) is distinct from connection health. Canonical health values are `online`, `attention`, and `offline`, mapping to the UI as `Online`, `Attention`, and `Offline`. The health timestamp must be shown with attention/offline states.
- Fiscal-day states map as `Opened` → `Open`, `CloseInitiated` → `Closing`, `CloseFailed` → `Close failed`, and `Closed` → `Closed`. A close failure is terminal until the operator retries or reconciles it. The UI must show recovery instructions and must not render it as in progress or successful.
- The UI's `Accepted`, `Yellow`, `Red`, and `Grey` labels are display outcomes, while the API has both receipt-processing status and `fdms.validation_color`. Do not equate `signed` with `accepted`. The MVP wait remains synchronous; pending UI state and `Prefer: respond-async` are deferred.
- The production onboarding form must add `environment`, ZIMRA device ID, activation key, branch, display name, serial number, and day-open time. It must call `POST /devices/verify`, show and require taxpayer confirmation, then call `POST /devices`. The activation key must be cleared and never retained after registration.
- Receipt creation requires the full fields in section 7, including line items, tax inputs, payments, buyer details when applicable, and print form. The demo form collects only invoice number, device, amount, and currency; it remains demo-only until the production form is added.
- Mock settings do not persist, and mock scenarios do not represent production configuration. Do not add backend endpoints for them without a separate product decision.
- RFC 7807 errors must drive visible validation, permission, conflict, unavailable-service, and recovery states. A failed API request must not be replaced with mock success data.
- Alerts use `Open` → `Acknowledged` → `Resolved`. An open alert can be acknowledged once; only an acknowledged alert can be resolved. Acknowledge and resolve are idempotent at the current state and return `409` for reversed transitions.

These gaps are recorded before backend integration; the walkthrough approval does not mean the reduced demo forms are production request schemas.

## 12. Sandbox

- A separate base URL **[assumption]**: `https://sandbox.<our-domain>/v1`, same endpoints and same shapes.
- Runs against our own simulator, not ZIMRA, with fake taxpayers.
- Magic values trigger errors, for example an `invoice_no` ending in `-RED` returns a Red receipt, `-GREY` a Grey one, `-TIMEOUT` simulates ZIMRA not answering. **[assumption]**
- Real ZIMRA testing uses `environment: "test"` on a real device registered in ZIMRA's test environment.

## 13. Limits and versioning

- Rate limits **[assumption]**: 600 requests a minute per key, 20 receipt creates per second per device. Per-device receipt creation is serialised by the system anyway.
- Request body maximum **[assumption]**: 1 MB.
- Versioned by path (`/v1`). Fields can be added without a version change; removing or changing one needs `/v2`.

## 14. Libraries

We provide thin clients in TypeScript and Python that:
- add the API key and an `Idempotency` retry loop keyed on `invoice_no`,
- use decimal strings for money,
- verify webhook signatures.

## 15. Open decisions

1. Whether more than one human user or staff role per business is required.
2. QR and verification code formats (spec section 11).
3. Whether an asynchronous receipt response is needed after real ZIMRA latency is measured.
4. Whether integrations must send `taxes` or we always compute them.
5. Receipt rendering: our PDF or text only for the MVP.
6. Rate limits and webhook signing method.
7. How ZIMRA treats one registered platform model serving multiple taxpayer accounts.

Resolved 6 December 2026:

- Dashboard sign-in uses email/password credentials verified by FastAPI, with a short-lived service JWT from the Next.js BFF to FastAPI and server-side account-to-business resolution.
- MVP account provisioning is operator-assisted; one login account maps to one business, and there is no self-service sign-up.
- Live dashboard integration allows alert acknowledge/resolve, API-key management, and queue-only receipt intake.

Resolved 5 December 2026:

- Production receipt entry will remain synchronous for MVP, with `Prefer: respond-async` deferred.
- Canonical health values are `online`, `attention`, and `offline`.
- Fiscal-day close failure is `CloseFailed`, separate from `CloseInitiated`.
- Production device onboarding uses verification plus confirmed registration and retains no activation key.
- Alerts use acknowledge followed by resolve.

## 16. Next document

`ROADMAP.md`.
