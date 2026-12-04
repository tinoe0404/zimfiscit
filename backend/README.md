# Backend

Python package source is under `src/zimfiscit/`; tests are under `tests/`.

`zimfiscit.config.Settings.from_env()` reads `APP_ENV`, `DATABASE_URL`, and
`LOG_LEVEL` from the process environment. `APP_ENV` defaults to `development`;
`DATABASE_URL` is required. Staging and production require PostgreSQL.

`zimfiscit.app.create_app()` creates the API with request IDs, JSON access logs,
and RFC 7807-style problem responses. The liveness route is `/health/live`;
readiness will be added once dependency checks can be performed.

Install the backend and development tools, then run the checks from this
directory:

```bash
python -m pip install -e ".[dev]"
ruff format --check .
ruff check .
mypy
pytest
```

Protocol signing remains unverified and is intentionally not implemented until
the ZIMRA examples are clarified and tested against its test environment.
