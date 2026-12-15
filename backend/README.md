# Backend

Python package source is under `src/zimfiscit/`; tests are under `tests/`.

`zimfiscit.config.Settings.from_env()` reads `APP_ENV`, `DATABASE_URL`, and
`LOG_LEVEL` from the process environment. `APP_ENV` defaults to `development`;
`DATABASE_URL` is required. Staging and production require PostgreSQL.

`zimfiscit.app.create_app()` creates the API with request IDs, JSON access logs,
and RFC 7807-style problem responses. The liveness route is `/health/live`.
The readiness route is `/health/ready`; it returns `503` until configuration is
loaded through `create_app_from_env()` or explicitly through `create_app(settings=...)`.

Install the backend and development tools, then run the checks from this
directory:

```bash
python -m pip install -e ".[dev]"
ruff format --check .
ruff check .
mypy
pytest
```

PostgreSQL integration tests create a unique temporary schema, run the Alembic
migrations in it, and remove only that schema afterward. Point them at a
PostgreSQL database where the test user can create and drop schemas:

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost/test_db \
  pytest tests/test_postgres_integration.py
```

They verify migrations, concurrent receipt numbering and idempotent replay,
ordered worker claims with expired-lease recovery, and business/device API-key
scope across devices and receipts. They skip when `TEST_DATABASE_URL` is unset;
SQLite tests remain the default fast suite.

Create and run database migrations from `backend/`:

```bash
DATABASE_URL=sqlite:///:memory: alembic upgrade head
DATABASE_URL=sqlite:///:memory: alembic downgrade base
```

For a local development server after setting `APP_ENV`, `DATABASE_URL`, and
`LOG_LEVEL`, use `uvicorn zimfiscit.app:create_app_from_env --factory`.

Dashboard live mode is protected by a Next.js BFF and a dashboard session.
Set `DASHBOARD_BFF_SECRET` to the same value used by the frontend; it must
contain at least 32 bytes. The BFF signs a short-lived HS256 JWT, and the API
resolves its subject (`accounts.id`) to the account's business. The login
endpoint `POST /api/v1/dashboard-auth/login` verifies email/password credentials
and requires the same `X-Dashboard-BFF-Secret` header. A missing or unknown
account receives `401`. The secret is server-only and must never be sent to the
browser. See [`docs/DASHBOARD_AUTH.md`](../docs/DASHBOARD_AUTH.md).

Provision a dashboard account after the `businesses` row exists:

```bash
zimfiscit-account --email owner@example.com --tin 1234567890
zimfiscit-account --email owner@example.com --reset-password
zimfiscit-account --email owner@example.com --unlink
```

The create command prompts for the password twice (minimum 12 characters).
Accounts are one-to-one with businesses in the MVP; there is no self-service
sign-up.

Run alert reconciliation as a separate process alongside the API:

```bash
ALERT_RECONCILIATION_INTERVAL_SECONDS=60 \
  python -m zimfiscit.alert_worker
```

The worker scans all devices immediately at startup and then after each
configured interval (default 60 seconds). It handles `SIGINT` and `SIGTERM`
for graceful shutdown, logs reconciliation counts, and exits on database or
reconciliation errors so a process supervisor can restart it.

FDMS calls remain disabled by default. To enable the typed client, set
`FDMS_ENABLED=true`, `FDMS_BASE_URL=https://...`, and, where required,
`FDMS_CLIENT_CERT` plus `FDMS_CLIENT_KEY`. Operation HTTP paths must be supplied
explicitly to `FdmsClient`; no unverified or guessed FDMS paths are enabled.
Receipt signing and live fiscal submission remain intentionally unimplemented.

The internal receipt submission service performs validation, canonical
idempotency hashing, and atomic numbering. `SqlAlchemyReceiptStore` implements
leased, in-order worker claims and retries the persisted signed payload. The API
exposes protected receipt reads and queue-only intake; it does not sign or submit
to FDMS. Counter projection remains provisional until it can be reconciled with
verified FDMS behavior.

`ApiKeyService` issues one-time business- or device-scoped bearer keys, stores
only their SHA-256 hashes, authenticates them with a constant-time hash
comparison, tracks successful use, and supports business-scoped revocation.
`GET /api/v1/business`, `GET /api/v1/devices`, and
`GET /api/v1/devices/{device_id}` derive tenant identity from the key and
enforce business- or device-level scope. Receipt list/detail reads are also
scoped to the key and expose normalized children without signing secrets.
Read-only fiscal-day summary, history, and counter endpoints use the same
scope, cursor pagination, and explicitly label local counter values as
provisional.
Alert reads and acknowledge/resolve actions are also scoped to the API key;
actions follow the documented open → acknowledged → resolved state machine.
`AlertGenerationService` reconciles stored blocked-device, failed fiscal-day
close, and accepted Red/Grey receipt conditions with per-device serialization
and deduplication. It preserves acknowledged/resolved state, does not
auto-resolve when a condition clears. The standalone alert worker invokes it
periodically; email/webhook delivery is not implemented.
Device responses contain stored data, not live FDMS health. The dashboard BFF
trust path, protected reads, and alert actions are implemented; API-key
management routes, device lifecycle actions, fiscal-day actions, and a
tax-calculating or FDMS-submitting receipt path are still pending. The current
receipt create route only validates, numbers, and queues; it returns
`status: "queued"` and does not sign, submit, or make receipts printable.
