# Zimfiscit

Fiscal gateway MVP monorepo.

## Repository layout

- [`backend/`](backend/): Python backend package and tests.
- [`frontend/`](frontend/): planned Next.js/TypeScript dashboard; the first implementation milestone uses mock data.
- [`docs/`](docs/): product, API, database, and ZIMRA protocol documentation.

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
