# Zimfiscit

Fiscal gateway MVP monorepo.

## Repository layout

- [`backend/`](backend/): Python backend package and tests.
- [`frontend/`](frontend/): Next.js/TypeScript dashboard with email/password
  sign-in, live API integration, and an explicitly labeled local demo mode.
- [`docs/`](docs/): product, API, database, authentication, and ZIMRA protocol
  documentation.

See the [build status tracker](docs/BUILD_STATUS.md) for what is built and what
remains, the [handoff and staging runbook](docs/HANDOFF.md) for setup and the
smoke-test checklist, and [dashboard authentication](docs/DASHBOARD_AUTH.md) for
the sign-in/BFF boundary and account provisioning.

## Backend tests

```bash
cd backend
python -m pip install -e ".[dev]"
ruff format --check .
ruff check .
mypy
pytest
```

These same checks run in GitHub Actions on Python 3.12 and 3.13.
