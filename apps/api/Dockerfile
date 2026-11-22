FROM python:3.12.8-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --system app && useradd --system --gid app --create-home app

FROM base AS builder
COPY --from=ghcr.io/astral-sh/uv:0.6.3 /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable --compile-bytecode

FROM base AS runtime
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/src ./src
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
ENV PYTHONPATH=/app/src
ENV PATH="/app/.venv/bin:$PATH"
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=10 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["uvicorn", "fdiq.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM builder AS dev
RUN uv sync --locked --all-groups --no-editable
CMD ["uvicorn", "fdiq.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
