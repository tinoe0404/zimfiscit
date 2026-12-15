FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml alembic.ini ./
COPY src ./src
COPY alembic ./alembic

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

EXPOSE 8000

ENTRYPOINT ["sh", "-c", "export APP_ENV=\"${APP_ENV:-development}\" DATABASE_URL=\"${DATABASE_URL:-postgresql+psycopg://zimfiscit:zimfiscit@postgres:5432/zimfiscit}\" LOG_LEVEL=\"${LOG_LEVEL:-INFO}\" DASHBOARD_BFF_SECRET=\"${DASHBOARD_BFF_SECRET:-local-dev-bff-secret-change-me-32bytes}\"; exec \"$@\"", "--"]
CMD ["uvicorn", "zimfiscit.app:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000"]
