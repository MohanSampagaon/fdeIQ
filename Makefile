COMPOSE = docker compose --env-file .env -f infra/docker-compose.yml

.PHONY: bootstrap up down reset migrate seed dev dev-api dev-worker dev-web doctor check test e2e eval load-test gen-client

bootstrap:
	@test -f .env || cp .env.example .env
	$(COMPOSE) build
	$(COMPOSE) up -d --wait postgres redis keycloak minio mailpit
	$(COMPOSE) run --rm db-init
	$(COMPOSE) run --rm --no-deps api python -m fdiq.configure_keycloak
	$(COMPOSE) run --rm minio-init
	$(COMPOSE) run --rm --no-deps api alembic upgrade head
	$(COMPOSE) up -d --wait api worker web
	$(COMPOSE) exec api python -m fdiq.seed
	@printf '\nFDIQ is ready:\n  App:       http://localhost:3000\n  API docs:  http://localhost:8000/docs\n  Keycloak:  http://localhost:8080\n  Mailpit:   http://localhost:8025\n  MinIO:     http://localhost:9001\n'
	@printf 'Seeded logins (passwords are local-development only):\n  customer / Customer123!\n  fde      / Fde123456!\n  expert   / Expert123!\n  admin    / Admin123456!\n'

up:
	@test -f .env || cp .env.example .env
	$(COMPOSE) up -d --wait postgres
	$(COMPOSE) run --rm db-init
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

reset:
	$(COMPOSE) down -v --remove-orphans

migrate:
	$(COMPOSE) up -d --wait postgres
	$(COMPOSE) run --rm db-init
	$(COMPOSE) run --rm --no-deps api alembic upgrade head

seed:
	$(COMPOSE) exec api python -m fdiq.seed

dev:
	@test -f .env || cp .env.example .env
	$(COMPOSE) up -d --wait postgres redis keycloak minio mailpit
	$(COMPOSE) run --rm db-init
	$(COMPOSE) run --rm --no-deps api python -m fdiq.configure_keycloak
	$(COMPOSE) run --rm minio-init
	$(COMPOSE) run --rm --no-deps api alembic upgrade head
	$(MAKE) -j3 dev-api dev-worker dev-web

dev-api:
	@test -f .env || cp .env.example .env
	cd apps/api && REDIS_URL=redis://localhost:6379/0 KEYCLOAK_URL=http://localhost:8080 S3_ENDPOINT_URL=http://localhost:9000 SMTP_HOST=localhost uv run --env-file ../../.env uvicorn fdiq.main:app --reload --host 0.0.0.0 --port 8000

dev-worker:
	@test -f .env || cp .env.example .env
	cd apps/api && REDIS_URL=redis://localhost:6379/0 S3_ENDPOINT_URL=http://localhost:9000 SMTP_HOST=localhost uv run --env-file ../../.env arq fdiq.worker.WorkerSettings

dev-web:
	@test -f .env || cp .env.example .env
	cd apps/web && KEYCLOAK_URL=http://localhost:8080 KEYCLOAK_PUBLIC_URL=http://localhost:8080 NEXTAUTH_URL=http://localhost:3000 uv run --no-project --env-file ../../.env -- npm run dev

doctor:
	./scripts/doctor.sh

check:
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest
	cd apps/web && npm run lint && npm run typecheck && npm test -- --run

test:
	cd apps/api && uv run pytest
	cd apps/web && npm test -- --run

e2e:
	cd apps/web && npx playwright install chromium && npm run e2e

eval:
	cd apps/api && uv run pytest tests/test_ai_evals.py

load-test:
	cd apps/api && uv run pytest -m performance tests/perf/test_discovery_load.py

gen-client:
	cd apps/api && uv run --locked python -c "import json; from fdiq.main import app; print(json.dumps(app.openapi()))" > ../web/openapi.json
	cd apps/web && npm run gen:api
