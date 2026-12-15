# Handoff and Staging Runbook

Last updated: 14 December 2026

This is the practical handoff document for an operator or another AI coding
agent continuing the MVP. It records the current state, the exact environment
setup, the smoke-test checklist, and the next work in priority order.

Read this with:

- [BUILD_STATUS.md](./BUILD_STATUS.md) for the living build snapshot.
- [DASHBOARD_AUTH.md](./DASHBOARD_AUTH.md) for the auth/BFF design.
- [END_TO_END_IMPLEMENTATION_PLAN.md](./END_TO_END_IMPLEMENTATION_PLAN.md) for
  full requirements and exit gates.

## 0. TL;DR

- Dashboard auth is **email/password**, verified by FastAPI. NextAuth and
  Google OAuth have been removed.
- The current database schema head is **`9c1d2e3f4a5b`**.
- The current staging database has the migration applied; the remaining setup
  is to seed a business, create a dashboard account, set frontend env values,
  start both services, and run the smoke test.
- Live writes are deliberately limited to alert acknowledge/resolve, API-key
  management, and **queue-only** receipt intake. Receipt intake does not sign,
  submit to ZIMRA, or claim printability.
- Do **not** implement real signing, QR derivation, FDMS submission, or
  fiscal-day close against ZIMRA until verified vectors and test access exist.

## 1. Current state

### Implemented

- Email/password dashboard accounts with salted scrypt password hashes,
  lockout after repeated failures, and operator-assisted provisioning.
- Dashboard session cookie signed with `DASHBOARD_SESSION_SECRET`; the browser
  never receives the BFF secret or business API keys.
- Next.js BFF that mints a 60-second HS256 service JWT for FastAPI.
- FastAPI resolves the account subject (`accounts.id`) to a business.
- Business, device, receipt, fiscal-day, and alert reads through the BFF.
- Receipt and device detail screens, including QR payload text, lines, taxes,
  payments, notes, buyer, credit/debit reference, and FDMS metadata.
- Cursor pagination for receipts, fiscal days, and alerts.
- Alert acknowledge/resolve.
- API-key list/create/revoke with the plaintext token shown once.
- Queue-only receipt intake with unambiguous zero/exempt tax-summary
  derivation.
- Stored-condition alert reconciliation worker.
- Alembic migrations, including `9c1d2e3f4a5b_email_password_accounts.py`.
- Tests: backend **129 passed, 9 skipped**; frontend **16 passed** in 3 files.

### Not implemented or blocked

- Verified non-zero tax calculation. Non-zero configured rates return
  `TAX_CALCULATION_REQUIRED` until ZIMRA rules/vectors are confirmed.
- Device lifecycle (taxpayer/device verification, registration, config sync,
  certificate lifecycle).
- Fiscal-day open/close workflows, scheduling, and FDMS reporting.
- Receipt signing, QR derivation, live FDMS submission, and printability.
- Alert delivery by email/webhook and alert auditability.
- Production hosting, secret management, monitoring, backup/restore, and
  security review.
- Multiple human users or staff roles per business.

### Working-tree caution

Check `git status` before starting. Several auth-related files may be
uncommitted. Do not reset, delete, or overwrite unrelated work. `.env` and
`.env.local` are local secret files and must never be committed.

## 2. Critical constraints

1. Business API keys and the BFF secret stay server-side only.
2. Never send `DASHBOARD_BFF_SECRET` or `DASHBOARD_SESSION_SECRET` to the
   browser.
3. Do not guess ZIMRA tax, signing, hash, counter, or QR rules. Only derive
   zero/exempt tax summaries without verified vectors.
4. Queue-only receipt intake must never claim a receipt is signed, submitted,
   accepted, or printable.
5. Live dashboard writes are limited to alert actions, API-key management, and
   queue-only receipt intake unless a later slice explicitly adds more.
6. One login account maps to one business in the current MVP.
7. Run backend commands with the project virtualenv, not the system Python.

## 3. Environment reference

### Backend (`backend/.env` or process environment)

| Variable | Required | Notes |
| --- | --- | --- |
| `APP_ENV` | Yes for deployed envs | `development`, `test`, `staging`, or `production` |
| `DATABASE_URL` | Yes | Postgres for staging/production; use `postgresql+psycopg://...` |
| `LOG_LEVEL` | No | Defaults are fine for development |
| `DASHBOARD_BFF_SECRET` | Yes for live dashboard | At least 32 UTF-8 bytes; identical to frontend |
| `ALERT_RECONCILIATION_INTERVAL_SECONDS` | No | Alert worker interval; default 60 |
| `FDMS_*` | No | Live FDMS remains blocked |

### Frontend (`frontend/.env.local`)

| Variable | Required | Notes |
| --- | --- | --- |
| `DASHBOARD_SESSION_SECRET` | Yes for live mode | At least 32 bytes; signs the dashboard session cookie |
| `BACKEND_API_URL` | Yes for live mode | FastAPI origin only, no path or query |
| `DASHBOARD_BFF_SECRET` | Yes for live mode | Must exactly match the backend value |

If those three frontend values are incomplete in development, the dashboard
falls back to the labeled **local demo mode** instead of live sign-in.

Generate secrets with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 4. Setup runbook

### 4.1 Prerequisites

- Python 3.12+
- Node.js 20.9+
- PostgreSQL: Neon (current staging setup) or local Docker

### 4.2 Install the backend

```bash
cd /Users/tinochan06/zimfiscit/backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

### 4.3 Create `backend/.env`

```env
APP_ENV=development
DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require'
LOG_LEVEL=INFO
DASHBOARD_BFF_SECRET='<at-least-32-byte-secret>'
```

Quote values that contain `&`, `>`, `<`, spaces, or shell metacharacters. The
file is sourced by the shell in the commands below, so unquoted Neon query
parameters can cause `parse error near '&'`.

Verify:

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
set -a; source .env; set +a
python -c "from zimfiscit.config import Settings; s=Settings.from_env(); print('ok', bool(s.dashboard_bff_secret))"
```

Expected: `ok True`.

### 4.4 Run migrations

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
set -a; source .env; set +a
alembic upgrade head
alembic current
```

Expected head: `9c1d2e3f4a5b (head)`.

### 4.5 Seed a business

A dashboard account must link to an existing business. There is no business UI
yet. Seed one:

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
set -a; source .env; set +a
python - <<'PY'
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from zimfiscit.config import Settings
from zimfiscit.models import Business

engine = create_engine(Settings.from_env().database_url)
with Session(engine) as session:
    tin = "1234567890"
    existing = session.scalar(select(Business).where(Business.tin == tin))
    if existing:
        print("business exists:", existing.id)
    else:
        business = Business(name="Demo Business", tin=tin)
        session.add(business)
        session.commit()
        print("created business:", business.id)
PY
```

### 4.6 Create the dashboard account

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
set -a; source .env; set +a
zimfiscit-account --email you@example.com --tin 1234567890 --name "Your Name"
```

It prompts for the password twice; minimum 12 characters. Other operations:

```bash
zimfiscit-account --email you@example.com --reset-password
zimfiscit-account --email you@example.com --unlink
```

If the command is not found, run `python -m pip install -e ".[dev]"` again with
the venv active.

### 4.7 Configure the frontend

```bash
cd /Users/tinochan06/zimfiscit/frontend
cp .env.example .env.local
```

Set:

```env
DASHBOARD_SESSION_SECRET=<32+ byte random secret>
BACKEND_API_URL=http://127.0.0.1:8000
DASHBOARD_BFF_SECRET=<exact same value as backend/.env>
```

Remove any old `AUTH_SECRET`, `AUTH_GOOGLE_ID`, or `AUTH_GOOGLE_SECRET` values.

### 4.8 Start the services

Backend:

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
set -a; source .env; set +a
uvicorn zimfiscit.app:create_app_from_env --factory --host 127.0.0.1 --port 8000
```

Frontend (separate terminal):

```bash
cd /Users/tinochan06/zimfiscit/frontend
npm install
npm run dev
```

Health checks:

```bash
curl -s http://127.0.0.1:8000/health/live
curl -s http://127.0.0.1:8000/health/ready
```

### 4.9 Docker Postgres alternative

If not using Neon:

```bash
docker run --name zimfiscit-postgres \
  -e POSTGRES_USER=zimfiscit \
  -e POSTGRES_PASSWORD=zimfiscit \
  -e POSTGRES_DB=zimfiscit \
  -p 5432:5432 \
  -d postgres:16
```

Then use:

```env
DATABASE_URL=postgresql+psycopg://zimfiscit:zimfiscit@localhost:5432/zimfiscit
```

## 5. Smoke test checklist

Run this after sign-in is working. Record pass/fail and any errors.

| Check | Expected |
| --- | --- |
| Open a protected route while signed out | Redirect to `/sign-in` |
| Sign in with wrong password | Visible "email or password is incorrect" error |
| Sign in with correct credentials | Redirect to `/dashboard`; profile shows the account name/email |
| Dashboard load | Business profile, devices, receipts, fiscal days, alerts load from the backend |
| Receipts list | Rows load; "Load more" appends the next cursor page |
| Fiscal days list | Rows load; pagination works |
| Alerts list | Rows load; pagination works |
| Receipt detail | QR payload text, lines, taxes, payments, buyer/notes/FDMS metadata render when present |
| Device detail | Device fields and recent activity render; activity is scoped to that device |
| Alert acknowledge | Status changes to acknowledged; survives reload |
| Alert resolve | Status changes to resolved; survives reload |
| API key create | Token is shown once and starts with `zfg_` |
| API key list | New key appears without the plaintext token |
| API key revoke | Key shows a revoked timestamp; it can no longer authenticate |
| Queue-only receipt intake (zero/exempt tax) | Returns queued receipt; UI labels it queued, not signed/printable |
| Queue-only receipt intake (non-zero tax) | Fails with `TAX_CALCULATION_REQUIRED`; no guessed tax is stored |
| Sign out | Session cookie removed; protected routes redirect to `/sign-in` |
| Browser/network inspection | No `DASHBOARD_BFF_SECRET`, business API key, or password hash appears |
| Unlinked account behavior | Account without a business link shows a visible access error, not mock data |

Expected limitations during the smoke test:

- A receipt is **queued only**. It is not signed, submitted, accepted by ZIMRA,
  or printable.
- Device onboarding and fiscal-day actions remain demo-only.
- Non-zero tax calculation is intentionally rejected.

## 6. Where things live

| Area | Path |
| --- | --- |
| Auth/session helpers (frontend) | `frontend/src/lib/session.ts`, `frontend/src/lib/session-token.ts` |
| Sign-in page and action | `frontend/src/app/sign-in/` |
| Route protection | `frontend/src/proxy.ts`, `frontend/src/app/(workspace)/layout.tsx` |
| BFF client | `frontend/src/lib/dashboard-api.ts` |
| Runtime parsers/mapping | `frontend/src/lib/dashboard-mapping.ts` |
| Live/demo provider | `frontend/src/components/dashboard-provider.tsx` |
| BFF API routes | `frontend/src/app/api/` |
| Dashboard screens | `frontend/src/app/(workspace)/` |
| Backend API | `backend/src/zimfiscit/api.py` |
| Dashboard JWT verification | `backend/src/zimfiscit/dashboard_auth.py` |
| Accounts and password logic | `backend/src/zimfiscit/accounts.py`, `backend/src/zimfiscit/passwords.py` |
| Account CLI | `backend/src/zimfiscit/account_admin.py` |
| Receipt submission/tax derivation | `backend/src/zimfiscit/receipt_service.py` |
| API keys | `backend/src/zimfiscit/api_keys.py` |
| Models | `backend/src/zimfiscit/models.py` |
| Migrations | `backend/alembic/versions/` |
| Tests | `backend/tests/`, `frontend/tests/` |

## 7. Validation commands

Backend:

```bash
cd /Users/tinochan06/zimfiscit/backend
source .venv/bin/activate
ruff format --check .
ruff check .
mypy
pytest -q
```

Expected: all checks pass; currently **129 passed, 9 skipped** (the skipped
tests need `TEST_DATABASE_URL`).

Frontend:

```bash
cd /Users/tinochan06/zimfiscit/frontend
npm run lint
npm run typecheck
npm test
npm run build
```

Expected: all pass; currently **16 passed** in 3 files.

Note: `npm run typecheck` needs generated Next.js route types. If TypeScript
reports missing `PageProps`/`LayoutProps`, run `npm run build` first (or delete
`.next` and rebuild).

## 8. Auth quick reference

- Sign-in: `POST /api/v1/dashboard-auth/login` with
  `X-Dashboard-BFF-Secret` and `{ "email", "password" }`.
- Session cookie: `zimfiscit_session`, HttpOnly, SameSite=Lax, Secure in
  production, 12-hour lifetime.
- BFF service JWT: HS256, `iss=zimfiscit-dashboard`, `aud=zimfiscit-api`,
  `token_use=dashboard_bff`, `sub=<accounts.id>`, 60-second lifetime.
- Backend resolves `accounts.id` to `accounts.business_id`.
- Lockout: 5 failed attempts, then 15 minutes.
- Provisioning CLI: `zimfiscit-account`.

Full details are in [DASHBOARD_AUTH.md](./DASHBOARD_AUTH.md).

## 9. Next work after the smoke test

Work in this order unless product priorities change:

1. **Finish and record the staging smoke test.** Fix defects found.
2. **Device lifecycle (local/admin only).** Add business-scoped device
   create/update/config endpoints for non-FDMS metadata. Label devices clearly
   as **not registered with ZIMRA** until registration is implemented. Wire the
   device form to those APIs.
3. **Fiscal-day workflows (safe local state only).** Define allowed local
   transitions and admin actions. Keep FDMS close/report submission blocked
   until the protocol is verified.
4. **Non-zero tax calculation.** Only after ZIMRA provides verified vectors,
   rounding rules, and examples. Until then keep `TAX_CALCULATION_REQUIRED`.
5. **Alert delivery and auditability.** Choose the email provider first; add
   delivery retries and an audit trail.
6. **Security and release readiness.** Secret custody/rotation, HTTPS,
   monitoring, backup/restore drills, rate limits, and threat review.
7. **ZIMRA integration.** Signing, QR, submission, fiscal-day close/reporting,
   and certificate lifecycle only after access, an activated test device, and
   corrected reproducible vectors.

## 10. Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `.env: parse error near '&'` or `'>'` | Quote the value in `backend/.env`; shell sourcing treats those characters specially |
| `ok False` for `dashboard_bff_secret` | The secret did not load or contains shell metacharacters; regenerate with `secrets.token_urlsafe(48)` and quote it |
| `DATABASE_URL is required` | `backend/.env` was not sourced or the variable is misnamed |
| `alembic current` is empty | The env was not sourced; rerun with `set -a; source .env; set +a` |
| Sign-in says temporarily unavailable | BFF secret mismatch, backend down, or database not configured; check backend logs |
| Sign-in says email/password incorrect for a known-good account | Account not created, password reset needed, or account locked; use `--reset-password` |
| Dashboard shows business-access error | Account is not linked to a business, or the business row is missing |
| App opens in local demo mode unexpectedly | `DASHBOARD_SESSION_SECRET`, `BACKEND_API_URL`, or `DASHBOARD_BFF_SECRET` is missing/short in `frontend/.env.local` |
| Cookie is not set in a production build over HTTP | Session cookies are `Secure` in production; use HTTPS |
| `zimfiscit-account: command not found` | Activate `.venv` and reinstall with `python -m pip install -e ".[dev]"` |
| Port 5432 already in use | Stop the other Postgres or map Docker to `-p 5433:5432` and update `DATABASE_URL` |
| Docker image pull ends with `unexpected EOF` | Retry `docker pull postgres:16`, or use Neon |

## 11. Definition of done for this stage

- A business row exists.
- A dashboard account is linked to that business.
- Backend and frontend run with matching BFF secrets.
- Sign-in, sign-out, and route protection work.
- Every read/detail/pagination screen loads from the backend.
- Alert acknowledge/resolve and API-key create/revoke work.
- Queue-only receipt intake succeeds for zero/exempt tax and rejects non-zero
  tax with `TAX_CALCULATION_REQUIRED`.
- No secret appears in the browser or logs.
- The smoke-test results and any defects are recorded before starting the next
  slice.
