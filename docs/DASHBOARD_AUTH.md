# Dashboard Authentication and BFF Boundary

Status: decided and implemented for the MVP, 14 December 2026.

This document records how the dashboard authenticates a business account holder,
how the Next.js backend-for-frontend (BFF) proves its identity to FastAPI, and
how accounts are provisioned. It is the reference for the auth-related entries
in `API_SPEC.md`, `SYSTEM_DESIGN.md`, and `DATABASE_DESIGN.md`.

## 1. Decision

| Concern | MVP decision |
| --- | --- |
| Sign-in method | Email + password verified by FastAPI; no external identity provider |
| Password storage | Per-account salted scrypt hash; plaintext passwords are never stored |
| Session storage | Signed HS256 JWT cookie (`zimfiscit_session`), HttpOnly, SameSite=Lax, Secure in production, 12-hour lifetime |
| Session identity | Internal account UUID (`accounts.id`); the JWT subject is that UUID |
| Browser credentials | Session cookie only; no backend or business API key ever reaches the browser |
| Browser-to-API path | Every dashboard read and action goes through Next.js route handlers |
| BFF-to-API trust | Short-lived HS256 service JWT signed with `DASHBOARD_BFF_SECRET` |
| Business resolution | FastAPI resolves the JWT subject (account UUID) through `accounts.id` and derives the business |
| Provisioning | Operator-assisted, server-side CLI; no self-service sign-up in the MVP |
| Human users | One login account per business; multiple human users per business are deferred |

Live mode is read-only except for acknowledging and resolving alerts, API-key
management, and queue-only receipt intake. Device onboarding, fiscal-day
open/close, and non-zero tax calculation remain blocked until their workflows
and requirements are implemented.

## 2. Sign-in and session

The dashboard's custom credential flow lives in:

- `frontend/src/lib/session-token.ts`: configuration checks, cookie name, JWT
  creation and verification.
- `frontend/src/lib/session.ts`: cookie read/write helpers for server code.
- `frontend/src/app/sign-in/actions.ts`: server action that calls the backend
  login endpoint and creates the session.

Sign-in flow:

1. The user submits email and password on `/sign-in`.
2. The server action calls `loginDashboardUser`, which sends
   `POST /api/v1/dashboard-auth/login` to FastAPI with the server-only
   `X-Dashboard-BFF-Secret` header.
3. FastAPI verifies the BFF client secret, looks up `accounts.email`, and
   verifies the password hash. On success it returns the account UUID, email,
   and display name.
4. The Next.js server signs a 12-hour session JWT with
   `DASHBOARD_SESSION_SECRET` and sets it as an HttpOnly cookie.
5. The user is redirected to `/dashboard`. Protected workspace routes and API
   routes verify the session cookie. Protected pages are checked in
   `frontend/src/proxy.ts` and again in the workspace layout.

Failed logins are throttled server-side: after 5 consecutive failures for an
account, further sign-in attempts are rejected for 15 minutes. A successful
login or password reset clears the failure counter and lockout.

An authenticated session proves identity only. It is not authorization: the
account UUID must resolve to an `accounts` row linked to a business, or the API
returns `401`.

### Local demo mode

Development runs in `local-demo` mode only when `NODE_ENV` is `development` and
the dashboard backend/auth settings are incomplete. In that mode the dashboard
uses mock data, labels every screen as a demo, and never calls the protected
backend. Missing configuration outside demo mode shows a configuration notice
on the sign-in page; it does not silently fall back to mock data or backend
access.

## 3. BFF-to-API authentication

The browser never calls FastAPI directly. For each BFF request, the Next.js
server:

1. Reads and verifies the session cookie with `getSession()`.
2. Rejects the request with `401` if no valid session is present.
3. Mints a service JWT valid for 60 seconds.
4. Calls FastAPI with `Authorization: Bearer <service JWT>`.

The service JWT is HS256 and contains:

| Claim | Value |
| --- | --- |
| `iss` | `zimfiscit-dashboard` |
| `aud` | `zimfiscit-api` |
| `sub` | Internal account UUID from the session |
| `token_use` | `dashboard_bff` |
| `iat` | Issue time |
| `exp` | Issue time + 60 seconds |

FastAPI verifies the signature, audience, issuer, required claims, and
`token_use`. It then looks up `accounts.id == sub`. A missing, expired,
malformed, wrongly signed, or unknown subject is rejected with `401`. The BFF
translates an unlinked or unauthenticated backend response into a `403`
business-access error for the browser, without disclosing backend details.

The resulting principal has the account's business and no device restriction.
The backend never accepts a caller-supplied `business_id` as tenant selection.
Alert actions are authorized by the same principal and scoped to the business
server-side.

### Why this design

- Forwarding the session cookie would make the Python service responsible for
  parsing and trusting the frontend's session format. A separate, narrow
  service token keeps that boundary explicit.
- The browser cannot mint a backend token because the shared secret exists only
  in server-side environments.
- The short lifetime limits the usefulness of a captured token. The MVP does
  not add a replay cache (`jti`); production transport must be HTTPS.
- Business API keys remain a POS/ERP integration credential. They are stored
  hashed, shown once, and never sent to the dashboard browser.

### Server-only configuration

| Variable | Where it is used | Notes |
| --- | --- | --- |
| `DASHBOARD_SESSION_SECRET` | Dashboard | Signs the session cookie; at least 32 bytes; never shared with FastAPI |
| `BACKEND_API_URL` | Dashboard server | FastAPI origin only, with no path or query; HTTP only for local development, HTTPS in production |
| `DASHBOARD_BFF_SECRET` | Dashboard server and FastAPI | At least 32 UTF-8 bytes; must match; also authenticates the login call; never exposed to the browser or committed |

`DASHBOARD_BFF_SECRET` should be generated independently per environment and
stored in each deployment's secret manager. Rotate it with a coordinated
deployment to both services in quick succession. Because tokens live for 60
seconds, any dashboard request issued between the two deployments can fail
until both services share the new secret; the MVP accepts one active secret per
process at a time. Rotating `DASHBOARD_SESSION_SECRET` invalidates existing
dashboard sessions immediately.

## 4. Account provisioning

Provisioning is operator-assisted in the MVP. There is no public sign-up or
in-app account creation.

An operator first verifies the customer and creates the `businesses` row, then
creates the dashboard account:

```bash
cd backend
DATABASE_URL=postgresql+psycopg://... \
  zimfiscit-account --email owner@example.com --tin 1234567890 --name "Owner"
```

The command prompts for the password twice (minimum 12 characters) unless
`--password` is passed for automation. Use `--business-id <uuid>` instead of
`--tin` when the TIN is ambiguous. The command refuses to:

- create an account for an unknown business,
- reuse an email address for another business,
- create a second account for a business that already has one.

Other operations:

```bash
# Reset a forgotten password (also clears any lockout)
zimfiscit-account --email owner@example.com --reset-password

# Remove an account
zimfiscit-account --email owner@example.com --unlink
```

The operation is intentionally not exposed over HTTP. The `accounts` table has
unique constraints on both `email` and `business_id`, so the database enforces
the one-to-one mapping even if the command is bypassed.

### Deferred identity work

- Multiple human users or staff roles per business.
- Self-service onboarding, invitations, and ownership transfer.
- Password self-service reset (email delivery) and multi-factor authentication.
- An audit trail for account and password changes.
- A replay cache for BFF tokens and a two-secret rotation window.

## 5. Implemented boundaries

| Path | Purpose | Authentication |
| --- | --- | --- |
| `/sign-in` | Email/password sign-in or local-demo entry | Public |
| `/api/v1/dashboard-auth/login` (FastAPI) | Verify email/password and return the account subject | `X-Dashboard-BFF-Secret` header, then credentials |
| `/api/dashboard` | Load the typed dashboard snapshot | Dashboard session, then BFF token |
| `/api/receipts` | Load cursor-paginated receipts, optionally device-scoped | Dashboard session, then BFF token |
| `/api/receipts/[receiptId]` | Load a full receipt detail record | Dashboard session, then BFF token |
| `/api/devices/[deviceId]` | Load a device detail record with recent receipts | Dashboard session, then BFF token |
| `/api/fiscal-days` | Load cursor-paginated fiscal days | Dashboard session, then BFF token |
| `/api/alerts` | Load cursor-paginated alerts | Dashboard session, then BFF token |
| `/api/alerts/[alertId]` | Acknowledge or resolve an alert | Dashboard session, then BFF token |
| `/api/api-keys` | List or create API keys for the linked business | Dashboard session, then BFF token |
| `/api/api-keys/[apiKeyId]` | Revoke an API key | Dashboard session, then BFF token |
| `/api/receipts` (POST) | Queue a receipt intake record (no signing/FDMS) | Dashboard session, then BFF token |
| `/api/v1/*` | Protected FastAPI business APIs | Business/device API key or BFF token |

The dashboard provider never falls back to mock data after an error in live
mode. Missing configuration, an unlinked account, or a backend failure is shown
as a visible load error.

### Live read scope

One `/api/dashboard` request loads the business profile, all devices, the first
page of receipts, the first page of fiscal days, the first page of alerts, and
each device's current fiscal day. Each list includes a next cursor; the receipts,
fiscal days, and alerts screens can load further pages without refetching the
whole snapshot.

Receipt and device detail screens call individual records through the BFF:
`GET /receipts/{id}` and `GET /devices/{id}`. Receipt detail displays the
verification code, QR data, normalized lines, taxes, payments, notes, buyer,
credit/debit reference, and FDMS metadata when present. Device activity uses the
`device_id` filter on `/receipts` so it is scoped to the device rather than the
loaded dashboard page.

Cursor pagination still has a visible boundary: the dashboard header metrics are
computed from loaded records only, and older pages are append-only until reload.
QR rendering is not implemented; the stored QR payload is shown as text.
