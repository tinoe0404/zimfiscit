# Database Design: Fiscal Gateway MVP

Status: draft v0.2, 4 December 2026
Follows `SYSTEM_DESIGN.md`. Database: Postgres (Neon). Migrations: Alembic. Access: SQLAlchemy.

## 1. What is verified and what is assumed

- **Verified (ZIMRA Gateway API spec v7.2, sections 1 to 10):** field names, lengths, enums, counters and validation rules used below.
- **Read and visually checked against the PDF:** spec sections 11 to 13 define QR construction, CSR/certificate requirements and receipt/fiscal-day hash and signature fields. The receipt hash examples and fiscal-day counter ordering are inconsistent, so signing-related stored values remain provisional pending ZIMRA clarification.
- **Assumed:** retention periods, row-level security, index choices. Marked **[assumption]**.

## 2. Conventions

- Primary keys: UUID, except where ZIMRA gives an integer ID, which we store as its own column.
- Our own timestamps: `timestamptz`, UTC.
- ZIMRA timestamps are Zimbabwe local time with no zone. Store them as `timestamp` (no zone) in columns named `*_local`, exactly as sent.
- Money and quantities: `numeric`, never floats. Prices and quantities `numeric(25,6)`, totals and tax `numeric(21,2)`, fiscal counters `numeric(19,2)` (as in the spec).
- Enums stored as `text` with a `CHECK` list, so adding a value is a simple migration.
- `businesses` is the tenant table: one business per account. Every business-data query is scoped to the authenticated business, directly or through its parent.

## 3. Entity overview

```
businesses 1--* api_keys
businesses 1--* devices 1--* device_keys
                              devices 1--* device_taxes
                              devices 1--* fiscal_days 1--* fiscal_day_counters
                              devices 1--* receipts 1--* receipt_lines / receipt_taxes / receipt_payments
devices 1--* alerts        businesses 1--* webhook_endpoints 1--* webhook_deliveries
append-only: audit_log, zimra_calls
```

## 4. Tenancy and access

### api_keys
| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| business_id | uuid FK | |
| name | text | label shown in dashboard |
| key_prefix | text | first characters, for display and lookup |
| key_hash | text | hash only; the key is shown once at creation |
| scope | text | business, or device (limited to one device) |
| device_id | uuid FK null | set when scope = device |
| last_used_at, revoked_at | timestamptz | |

### users
Human identity is authenticated with Google OAuth through Auth.js (NextAuth). Persist the Google subject (`sub`) to business mapping server-side before exposing protected business data routes; the Next.js BFF must resolve this mapping and never trust a caller-supplied business ID. Account provisioning is still to be designed. The MVP documents the business account holder only; staff users and role design are not included.

### businesses
The taxpayer and tenant behind one or more devices. A business account holder owns this record; POS/ERP providers are integration clients, not tenants.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| name | text | from ZIMRA `taxPayerName` |
| tin | char(10) | `taxPayerTIN`, 10 digits |
| vat_number | char(9) null | absent if not a VAT payer |
| created_at | timestamptz | |

Unique: `tin`, enforcing one business account per taxpayer in this platform. The ZIMRA device-model registration question is separate from application tenancy.

## 5. Devices and keys

### devices
One row per ZIMRA-registered device. This row is also the **lock point**: counters and the hash chain are read and updated under `SELECT ... FOR UPDATE` on it.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| business_id | uuid FK | |
| environment | text | test, production |
| zimra_device_id | integer | ZIMRA `deviceID`. Unique with `environment` |
| serial_no | text | up to 20 chars |
| model_name, model_version | text | sent in every request header; must be registered with ZIMRA |
| status | text | pending, active, blocked, error |
| branch_name | text | from `getConfig` |
| branch_address | jsonb | province, city, street, houseNo |
| branch_contacts | jsonb | phone, email |
| operating_mode | text | Online, Offline (set only by a ZIMRA officer) |
| day_max_hrs | integer | `taxPayerDayMaxHrs` |
| day_end_notify_hrs | integer | `taxpayerDayEndNotificationHrs` |
| qr_url | text | base URL for QR code |
| certificate_valid_till | date | from `getConfig` |
| ping_interval_min | integer | from `ping` response |
| last_ping_at | timestamptz | |
| config_synced_at | timestamptz | |
| day_open_time_local | time | our scheduler setting **[assumption: 05:00]** |
| current_fiscal_day_no | integer null | |
| last_receipt_counter | integer | resets to 0 each new day |
| last_receipt_global_no | integer | continues across days |
| last_receipt_hash | bytea null | previous-receipt hash for the chain |
| active_key_id | uuid FK | points to `device_keys` |
| created_at | timestamptz | |

The activation key is used once for registration and **not stored** after it succeeds. If registration fails and must be retried, keep it encrypted only until success or expiry.

### device_keys
Holds the `key_reference` idea: devices point to a key row, not to a key.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| device_id | uuid FK | |
| kind | text | managed (we hold it), external (customer or HSM, later) |
| algorithm | text | ecdsa-p256 (preferred), rsa-2048 |
| public_key_pem | text | |
| encrypted_private_key | bytea null | AES-GCM ciphertext; null for external keys |
| key_nonce | bytea null | |
| encrypted_data_key | bytea null | data key, itself encrypted by the master key |
| master_key_version | text null | which master key encrypted the data key |
| certificate_pem | text null | issued by FDMS |
| certificate_thumbprint | text null | |
| certificate_valid_till | date null | |
| active | boolean | one active key per device (partial unique index) |
| created_at, retired_at | timestamptz | retired keys stay, to verify old signatures |

The master key is **never** in the database. Private keys are decrypted only inside the worker's signing module. No API returns key columns.

### device_taxes
Tax rates the device may use, refreshed from `getConfig`.

| Column | Type | Notes |
| --- | --- | --- |
| device_id | uuid FK | |
| tax_id | integer | ZIMRA `taxID` |
| tax_name | text | |
| tax_percent | numeric(5,2) null | null for exempt |
| tax_code | text null | letter printed on receipts; our mapping **[assumption]** |
| valid_from, valid_till | date | |

Primary key: `(device_id, tax_id, valid_from)`. Rates come from here, never hard-coded.

## 6. Fiscal days

### fiscal_days
| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| device_id | uuid FK | |
| fiscal_day_no | integer | |
| status | text | Opened, CloseInitiated, Closed, CloseFailed |
| opened_at_local | timestamp | as sent to `openDay` |
| open_acknowledged_at | timestamptz null | when FDMS confirmed the open |
| closed_at_local | timestamp null | |
| reconciliation_mode | text null | Auto, Manual |
| closing_error_code | text null | BadCertificateSignature, MissingReceipts, ReceiptsWithValidationErrors, CountersMismatch |
| last_receipt_counter | integer | |
| fdms_signature | bytea null | day-close confirmation to keep |
| created_at | timestamptz | |

Unique: `(device_id, fiscal_day_no)`. Partial unique index: only one non-closed day per device.

### fiscal_day_counters
One row per counter that is not zero.

| Column | Type | Notes |
| --- | --- | --- |
| fiscal_day_id | uuid FK | |
| counter_type | text | SaleByTax, SaleTaxByTax, CreditNoteByTax, CreditNoteTaxByTax, DebitNoteByTax, DebitNoteTaxByTax, BalanceByMoneyType |
| currency | char(3) | ISO 4217 |
| tax_id | integer null | for the "by tax" types |
| tax_percent | numeric(5,2) null | |
| money_type | text null | Cash, Card, MobileWallet, Coupon, Credit, BankTransfer, Other |
| value | numeric(19,2) | signed |

Unique on all key columns together (treat nulls as equal). Updated in the **same transaction** that signs a receipt, so counters can never drift from receipts.

## 7. Receipts

### receipts
| Column | Type | Notes |
| --- | --- | --- |
| id | uuid PK | |
| device_id | uuid FK | |
| business_id | uuid FK | for the invoice number rule |
| fiscal_day_id | uuid FK | |
| receipt_type | text | FiscalInvoice, CreditNote, DebitNote |
| currency | char(3) | |
| receipt_counter | integer | per day, from 1 |
| receipt_global_no | integer | per device, ascending |
| invoice_no | text | up to 50 chars; invoice number supplied by the business or its POS/ERP integration |
| request_hash | bytea | hash of the canonical invoice request, to detect a reused invoice number with different content |
| receipt_date_local | timestamp | |
| lines_tax_inclusive | boolean | |
| receipt_total | numeric(21,2) | |
| print_form | text | Receipt48, InvoiceA4 |
| receipt_notes | text null | required for credit and debit notes |
| buyer | jsonb null | registerName, tradeName, TIN, VAT number, address, contacts |
| credit_debit_ref | jsonb null | original receiptID, or deviceID + global number + fiscal day number |
| signing_string | text | exact string that was hashed and signed (format defined in spec section 13) |
| receipt_hash | bytea | SHA-256 |
| device_signature | bytea | |
| verification_code | text | derived per spec |
| qr_data | text | |
| status | text | queued, signed, submitting, accepted, failed |
| submit_attempts | integer | |
| next_attempt_at | timestamptz null | |
| last_error | jsonb null | HTTP status, ZIMRA error code, message |
| fdms_receipt_id | bigint null | |
| fdms_server_date | timestamptz null | |
| fdms_signature | bytea null | |
| validation_color | text null | Green, Yellow, Red, Grey |
| validation_errors | jsonb null | list of RCPT codes |
| created_at, updated_at | timestamptz | |

Constraints and indexes
- Unique `(device_id, receipt_global_no)`.
- Unique `(device_id, fiscal_day_id, receipt_counter)`.
- Unique `(business_id, invoice_no)`. This is the **idempotency key**: ZIMRA requires invoice numbers to be unique per taxpayer (RCPT013). A repeat request with the same `request_hash` returns the stored result; a different hash returns a conflict.
- Index for the worker: `(device_id, receipt_global_no)` where `status in ('signed','submitting')`.
- Index for the dashboard: `(device_id, validation_color)` where color is Red or Grey **[assumption]**.

Status flow: queued → signed → submitting → accepted. A permanent rejection moves to failed. Receipts are **never deleted or edited** after signing. Corrections are new credit or debit notes.

### receipt_lines
`receipt_id, line_no, line_type (Sale, Discount), hs_code (text, up to 8), name (up to 200), price numeric(25,6) null, quantity numeric(25,6), line_total numeric(21,2), tax_code, tax_percent numeric(5,2) null, tax_id integer`.

### receipt_taxes
`receipt_id, tax_id, tax_code, tax_percent null, tax_amount numeric(21,2), sales_amount_with_tax numeric(21,2)`.

### receipt_payments
`receipt_id, money_type, payment_amount numeric(21,2)`. Cash payments store the amount without change given.

## 8. Ordering and concurrency

The database, not the queue, guarantees order. Inside one transaction:

1. `SELECT ... FOR UPDATE` the device row.
2. Check the fiscal day is open.
3. Read `last_receipt_counter`, `last_receipt_global_no`, `last_receipt_hash`.
4. Insert the receipt with the next numbers and hash, update the day's counters, update the device row.
5. Commit.

Unique constraints are the safety net if a bug skips the lock. Submission to ZIMRA picks the lowest `receipt_global_no` with status `signed` for a device and never skips ahead.

If the queue library keeps its own tables, those are separate; our `receipts.status` stays the source of truth. If the queue needs advisory locks or LISTEN/NOTIFY, use Neon's **direct** connection for the worker, not the pooled one.

## 9. Alerts and notifications

### alerts
`id, device_id, type, severity, status (open, resolved), opened_at, resolved_at, details jsonb, last_notified_at`.
Types: certificate_expiring, certificate_expired, day_not_opened, day_too_long, close_failed, queue_behind, receipt_red, receipt_grey, ping_failed, device_blocked.
Partial unique index: one **open** alert per `(device_id, type)`, so a repeating condition updates one alert and does not flood.

### alert_contacts
`id, business_id, channel (email), address, active`.

### webhook_endpoints and webhook_deliveries
Endpoints: `id, business_id, url, secret_hash, events text[], active`.
Deliveries: `id, endpoint_id, event, payload jsonb, status, attempts, next_attempt_at, last_response_code, created_at`. Retried with backoff.

## 10. Logs

### zimra_calls (append-only)
`id, device_id, endpoint, operation_id (ZIMRA operationID), http_status, error_code, duration_ms, at`. No request bodies and nothing secret. Used to debug disputes with ZIMRA.

### audit_log (append-only)
`id, at, actor_type (api_key, business_user, worker, system), actor_id, action, device_id null, details jsonb, ip`.
Every signing, key creation, key access, certificate renewal, device status change and API key change is logged. Revoke `UPDATE` and `DELETE` on this table for the application role.

## 11. Security and data protection

- Encrypt device private keys as in section 5; master key outside the database.
- Application role has no rights to alter `audit_log` or `zimra_calls`.
- Consider Postgres row-level security keyed on `business_id` as a second barrier **[assumption]**.
- Buyer details are personal data. Check Zimbabwe data-protection rules for retention and access before real customers.
- Backups: encrypted, with a restore test. A lost key means re-registering the device with ZIMRA.

## 12. Retention

**[assumption]** Keep receipts and fiscal days for as long as ZIMRA's record-keeping rules require. I have not read ZIMRA's record-keeping page; confirm the period before setting any deletion policy. Never delete signed receipts inside that period. Prune `zimra_calls` and delivered `webhook_deliveries` after a set number of days.

## 13. Open decisions

1. Confirm QR and signature examples against ZIMRA's test service and real returned data.
2. Business account provisioning and any future multi-user business membership model.
3. Which queue library, and whether it needs the direct connection.
4. Retention period for receipts and logs.
5. Whether to use row-level security from the start.
6. Whether dashboard identity mapping lives here or only in the auth provider.

## 14. Next documents

`API_SPEC.md`, `ROADMAP.md`.
