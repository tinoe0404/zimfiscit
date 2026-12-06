# Dashboard Authentication and BFF Boundary

Status: decided and implemented for the MVP, 6 December 2026.

This document records how the dashboard authenticates a business account holder,
how the Next.js backend-for-frontend (BFF) proves its identity to FastAPI, and
how accounts are provisioned. It is the reference for the auth-related entries
in `API_SPEC.md`, `SYSTEM_DESIGN.md`, and `DATABASE_DESIGN.md`.

## 1. Decision

| Concern | MVP decision |
| --- | --- |
| Sign-in provider | Google OAuth through Auth.js (NextAuth v5) |
| Session storage | Encrypted JWT session cookie managed by Auth.js |
| Session identity | Google's stable `sub` claim, exposed as `session.user.id` |
| Browser credentials | Auth.js session cookie only; no backend or business API key ever reaches the browser |
| Browser-to-API path | Every dashboard read and alert action goes through Next.js route handlers |
| BFF-to-API trust | Short-lived HS256 service JWT signed with `DASHBOARD_BFF_SECRET` |
| Business resolution | FastAPI resolves the JWT subject to `accounts.google_subject` and derives the business |
| Provisioning | Operator-assisted, server-side; no self-service sign-up in the MVP |
| Human users | One Google account per business; multiple human users per business are deferred |

The dashboard is read-only in live mode except for acknowledging and resolving
alerts. Receipt creation, device onboarding, fiscal-day open/close, and settings
changes remain local-demo-only until their production forms and backend
workflows are implemented.

## 2. Sign-in and session

The dashboard configures the Google provider in `frontend/src/auth.ts`.

- `AUTH_SECRET` encrypts and signs the Auth.js session cookie.
- `AUTH_GOOGLE_ID` and `AUTH_GOOGLE_SECRET` are the Google OAuth client
  credentials.
- The `signIn` callback accepts only a Google account whose profile reports
  `email_verified: true`.
- The `session` callback copies the token subject (`sub`) to
  `session.user.id`. For the Google provider this is the stable Google subject,
  not an email address.
- The strategy is `jwt`; no Auth.js adapter or session table is used.
- The signed-in user is redirected to `/dashboard`. Protected workspace routes
  are checked in `frontend/src/proxy.ts` and again in the workspace layout.

The Google OAuth redirect URI is
`http://localhost:3000/api/auth/callback/google` for local development. Use the
deployed origin's equivalent path elsewhere.

A Google subject proves identity only. It is not authorization: an account must
also have a matching row in `accounts`, or the API returns `401`.

### Local demo mode

Development runs in `local-demo` mode only when `NODE_ENV` is `development` and
none of the Google settings are configured. In that mode the dashboard uses
mock data, labels every screen as a demo, and never calls the protected backend.
Missing Google configuration outside demo mode shows a configuration notice on
the sign-in page; it does not silently fall back to mock data or backend access.

## 3. BFF-to-API authentication

The browser never calls FastAPI directly. For each BFF request, the Next.js
server:

1. Reads the Auth.js session with `auth()`.
2. Rejects the request with `401` if no user subject is present.
3. Mints a service JWT valid for 60 seconds.
4. Calls FastAPI with `Authorization: Bearer <service JWT>`.

The service JWT is HS256 and contains:

| Claim | Value |
| --- | --- |
| `iss` | `zimfiscit-dashboard` |
| `aud` | `zimfiscit-api` |
| `sub` | Google subject from `session.user.id` |
| `token_use` | `dashboard_bff` |
| `iat` | Issue time |
| `exp` | Issue time + 60 seconds |

FastAPI verifies the signature, audience, issuer, required claims, and
`token_use`. It then looks up `accounts.google_subject == sub`. A missing,
expired, malformed, wrongly signed, or unlinked subject is rejected with `401`.
The BFF translates an unlinked or unauthenticated backend response into a `403`
business-access error for the browser, without disclosing backend details.

The resulting principal has the account's business and no device restriction.
The backend never accepts a caller-supplied `business_id` as tenant selection.
Alert actions are authorized by the same principal and scoped to the business
server-side.

### Why this design

- Forwarding the Auth.js cookie would make the Python service responsible for
  parsing and trusting the frontend's encrypted cookie format. A separate,
  narrow service token keeps that boundary explicit.
- The browser cannot mint a backend token because the shared secret exists only
  in server-side environments.
- The short lifetime limits the usefulness of a captured token. The MVP does
  not add a replay cache (`jti`); production transport must be HTTPS.
- Business API keys remain a POS/ERP integration credential. They are stored
  hashed, shown once, and never sent to the dashboard browser.

### Server-only configuration

| Variable | Where it is used | Notes |
| --- | --- | --- |
| `AUTH_SECRET` | Dashboard | Auth.js cookie encryption; never shared with FastAPI |
| `AUTH_GOOGLE_ID` | Dashboard | Google OAuth client ID |
| `AUTH_GOOGLE_SECRET` | Dashboard | Google OAuth client secret |
| `BACKEND_API_URL` | Dashboard server | FastAPI origin only, with no path or query; HTTP only for local development, HTTPS in production |
| `DASHBOARD_BFF_SECRET` | Dashboard server and FastAPI | At least 32 UTF-8 bytes; must match; never exposed to the browser or committed |

`DASHBOARD_BFF_SECRET` should be generated independently per environment and
stored in each deployment's secret manager. Rotate it with a coordinated
deployment to both services in quick succession. Because tokens live for 60
seconds, any dashboard request issued between the two deployments can fail
until both services share the new secret; the MVP accepts one active secret per
process at a time.

## 4. Account provisioning

Provisioning is operator-assisted in the MVP. There is no public sign-up,
in-app account creation, or self-service linking of a Google account to a
business.

An operator first verifies the customer and creates the `businesses` row, then
links the verified Google subject:

```bash
cd backend
DATABASE_URL=postgresql+psycopg://... \
  zimfiscit-link-account --google-subject '<google-sub>' --tin 1234567890
```

Use `--business-id <uuid>` instead of `--tin` when the TIN is ambiguous. The
command is idempotent for an identical mapping and refuses to:

- link an unknown business,
- move one Google subject to a second business,
- link a second Google subject to a business that already has one.

To replace a Google account, unlink the old subject and link the new one:

```bash
zimfiscit-link-account --google-subject '<old-google-sub>' --unlink
```

The operation is intentionally not exposed over HTTP. The `accounts` table has
unique constraints on both `google_subject` and `business_id`, so the database
enforces the one-to-one mapping even if the command is bypassed.

### Deferred identity work

- Multiple human users or staff roles per business.
- Self-service onboarding, invitations, and ownership transfer.
- Linking by email domain, Google Workspace tenant, or group.
- An audit trail for account-linking changes.
- A replay cache for BFF tokens and a two-secret rotation window.

## 5. Implemented boundaries

| Path | Purpose | Authentication |
| --- | --- | --- |
| `/sign-in` | Google sign-in or local-demo entry | Public |
| `/api/auth/[...nextauth]` | Auth.js callbacks | Public |
| `/api/dashboard` | Load the typed dashboard snapshot | Auth.js session, then BFF token |
| `/api/receipts` | Load cursor-paginated receipts, optionally device-scoped | Auth.js session, then BFF token |
| `/api/receipts/[receiptId]` | Load a full receipt detail record | Auth.js session, then BFF token |
| `/api/devices/[deviceId]` | Load a device detail record with recent receipts | Auth.js session, then BFF token |
| `/api/fiscal-days` | Load cursor-paginated fiscal days | Auth.js session, then BFF token |
| `/api/alerts` | Load cursor-paginated alerts | Auth.js session, then BFF token |
| `/api/alerts/[alertId]` | Acknowledge or resolve an alert | Auth.js session, then BFF token |
| `/api/api-keys` | List or create API keys for the linked business | Auth.js session, then BFF token |
| `/api/api-keys/[apiKeyId]` | Revoke an API key | Auth.js session, then BFF token |
| `/api/receipts` (POST) | Queue a receipt intake record (no signing/FDMS) | Auth.js session, then BFF token |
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
