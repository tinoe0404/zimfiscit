# MVP Build Requirements

Status: draft v0.1, 4 December 2026

## 1. Documentation set

- [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md): architecture, components and reliability rules.
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md): tables, concurrency and key storage.
- [API_SPEC.md](API_SPEC.md): HTTP API contract and MVP behaviour.
- [ROADMAP.md](ROADMAP.md): implementation phases and gates.
- [FISCAL_DEVICE_GATEWAY_API_V7.2.md](FISCAL_DEVICE_GATEWAY_API_V7.2.md): searchable extraction of ZIMRA's 77-page source PDF.
- [Fiscal Device Gateway API v7.2 - clients (1).pdf](Fiscal%20Device%20Gateway%20API%20v7.2%20-%20clients%20(1).pdf): original source document.

## 2. Verified from ZIMRA sections 11 to 13

- Use ECDSA P-256 first or RSA 2048.
- Generate and store the SHA-256 hash and private-key signature for each receipt and fiscal-day report.
- Concatenate signing fields in the documented order, without separators.
- Use cents for receipt totals and tax/fiscal counter amounts.
- Format integer tax percentages as `15.00`; format decimal percentages with a dot and two decimal places.
- Include `previousReceiptHash` for every receipt after the first in a fiscal day.
- QR data is the first 16 characters of the MD5 of the hexadecimal `ReceiptDeviceSignature`.
- Format device ID and global receipt number to 10 digits. Format receipt date as `ddMMyyyy`.
- Append QR components to `qrUrl` after ensuring it ends with `/`.
- The CSR common name is `ZIMRA-<serial>-<10-digit zero-padded device ID>`.
- Any provided CSR country, organisation or state fields must be `ZW`, `Zimbabwe Revenue Authority` and `Zimbabwe`.

The receipt hash examples' published concatenated strings do not produce their printed SHA-256 hashes, and the USD example omits the receipt's first six fields from its displayed hash input (page 73). The QR examples provide `receiptQrData` values but not their corresponding device-signature inputs (page 63). The documented fiscal-day counter sort rule conflicts with the ordering in its worked concatenation example (page 76). Page 77 shows a sample fiscal-day signature, but does not identify a key that reproduces it. Do not implement receipt hashing, QR-data derivation, fiscal-day string construction or signing until ZIMRA provides clarification or reproducible test vectors.

## 3. Inputs needed before implementation

The dashboard with live read integration and local demo mode is already built. End-to-end FDMS testing still requires:

1. ZIMRA test-environment account and test-device access.
2. One test device ID, serial number and activation key; provide these through a secure secrets channel, not source control.
3. ZIMRA's registered `DeviceModelName` and `DeviceModelVersionNo` values for the client request headers.
4. Corrected, reproducible receipt hash/signature examples and clarification of fiscal-day counter ordering.
5. Written confirmation of whether the registered device model may serve multiple taxpayer accounts, or the per-taxpayer registration model ZIMRA requires.
6. Hosting decision for the FastAPI API and long-running Python worker.
7. Domain names for production and sandbox API endpoints.
8. Preferred secret manager and Postgres host.
9. Email provider and sender identity for alerts.
10. Confirmation of the first design partner and their POS/ERP integration shape.

## 4. Technical decisions

These are implementation defaults for the first build; change them only if ZIMRA or infrastructure testing requires it:

- Email/password accounts verified by FastAPI for dashboard sign-in; browser-to-API requests use a session-checking Next.js BFF that mints a short-lived service JWT. `DASHBOARD_SESSION_SECRET` and the shared `DASHBOARD_BFF_SECRET` are environment-only, and passwords are stored hashed. Account creation is operator-assisted with one login account per business in the MVP.
- Python/FastAPI plus SQLAlchemy/Alembic.
- Postgres/Neon with the worker using the direct database connection.
- ECDSA P-256 for new device keys.
- Managed private keys encrypted with AES-GCM and a host secret manager master key.
- One worker replica initially, protected by database device-row locks.
- Next.js dashboard and Vercel after the API and worker prove reliable.
- Email alerts before WhatsApp.
- No customer-held keys or HSM support in the MVP.

## 5. First implementation slice

Build and verify this slice after the business-account API contract is frozen:

1. Business-scoped database migrations and per-device locking.
2. ZIMRA registration, CSR, certificate, `getConfig` and `ping` client.
3. Receipt signing-string construction, the SHA-256 primitive, QR URL and verification-code formatting where covered by reproducible examples. Keep receipt hashing, cryptographic signing, QR-data derivation and fiscal-day string construction blocked until test vectors are available.
4. One business account, one device, one fiscal day, one valid receipt and one close.
5. Unit tests for the section 13 examples.
6. ZIMRA test-environment end-to-end test.

## 6. External blockers

The repository has a Python core for schema, validation, fiscal-day transitions, a durable receipt queue, scoped read APIs, and a local FDMS simulator, plus a Next.js dashboard with authenticated live reads and a labeled local demo. It does not yet include verified ZIMRA signing/submission, device lifecycle operations, or a production deployment. ZIMRA test access is the most important end-to-end blocker; the hash/QR example inconsistencies are the protocol implementation blocker.

No signing implementation has been verified against ZIMRA. Any implementation remains **unverified** until it passes the ZIMRA test environment with a registered test device.
