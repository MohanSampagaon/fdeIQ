# FDIQ

FDIQ helps customers shape a problem into a validated requirement, discover
Forward Deployed Engineers (FDEs), and assemble a small delivery POD. Phase 0
provides a local-first development stack and role-aware product shell.

## 10-minute local quick start

Requirements: Git, Docker Desktop (or Docker Engine with Compose v2), and
VS Code. Allocate at least 8 GiB of memory to Docker. No cloud account or AI
key is required.

```sh
git clone <repository-url>
cd fdiq
make doctor
make bootstrap
```

`make bootstrap` copies `.env.example` to `.env` if needed, builds the images,
starts healthy infrastructure, creates the local object-storage bucket, runs
database migrations, starts the API/worker/web, and inserts synthetic demo
data. Keycloak imports the local realm and its users on first startup. Image
and package downloads are required the first time; the default fake AI and
local services do not call cloud services afterward.

Open the application at <http://localhost:3000>. Sign in with any account:

| Role | Username | Password | Local home |
|---|---|---|---|
| Customer | `customer` | `Customer123!` | Requirements |
| FDE | `fde` | `Fde123456!` | FDE profile |
| Expert | `expert` | `Expert123!` | Expert review queue |
| Admin | `admin` | `Admin123456!` | Platform overview |

These are development-only credentials. Do not reuse them outside a local
development environment.

| Service | URL |
|---|---|
| Web app | <http://localhost:3000> |
| API docs | <http://localhost:8000/docs> |
| API health/readiness | <http://localhost:8000/healthz> / <http://localhost:8000/readyz> |
| Keycloak | <http://localhost:8080> |
| Mailpit | <http://localhost:8025> |
| MinIO console | <http://localhost:9001> |

MinIO's local console credentials are `minioadmin` / `minio-local-password`.
Keycloak's local admin credentials are `admin` / `admin-local-password`.
The API's `GET /api/v1/session/me` endpoint requires a Keycloak access token;
the API verifies its RS256 signature against the realm's cached JWKS and checks
the issuer and `fdiq-api` audience. The public `GET /api/v1/session` endpoint
only advertises the browser login URL.

Use **Create account** on the home page to register a customer through the
local Keycloak realm. Keycloak sends verification and invitation messages to
Mailpit. New customers create an organization during onboarding; its creator is
the initial owner. Owners can invite teammates from their workspace. The browser
keeps only Auth.js's httpOnly, encrypted session cookie; API access and refresh
tokens are retained server-side and are never returned in the session payload.
Account export and deletion currently create auditable requests for staff
processing; neither action downloads data or deletes the account immediately.

Google and Microsoft are optional Keycloak identity brokers. Add each provider's
client ID and client secret to `.env`, register the callback URL shown below,
then run `make bootstrap` (or `make dev`) to configure the realm:

| Provider | Callback URL |
|---|---|
| Google | `http://localhost:8080/realms/fdiq/broker/google/endpoint` |
| Microsoft | `http://localhost:8080/realms/fdiq/broker/microsoft/endpoint` |

With no client IDs configured, these sign-in options remain disabled. Local
username/password sign-in and the seeded accounts do not require external
accounts.

Postgres runs with separate credentials: `fdiq` is used for migrations, while
the API and worker use the non-superuser `fdiq_runtime` role. `db-init`
provisions that role and grants default table privileges. Tenant-scoped tables
use forced row-level security in addition to the API's centralized policy
checks; do not point the API at the migration/superuser URL.

## Development commands

| Command | Action |
|---|---|
| `make bootstrap` | Build and initialize the complete stack |
| `make up` / `make down` | Start or stop the stack |
| `make reset` | Stop the stack and delete its local data volumes |
| `make migrate` / `make seed` | Apply migrations or seed the running API |
| `make dev` | Run infrastructure in Docker and API/web with host hot reload |
| `make doctor` | Check Docker/Compose versions, memory, and required host ports |
| `make check` | Run API lint/format/type/tests and web lint/type/tests |
| `make test` | Run API and web test suites |
| `make e2e` | Run the Playwright browser tests (after `make bootstrap`) |
| `make load-test` | Measure PostgreSQL discovery p95 with 10,000 synthetic profiles |
| `make gen-client` | Regenerate TypeScript types from the API OpenAPI schema |

`make reset && make bootstrap` returns to an empty local database and seeds it
again. It removes Docker volumes for this Compose project.

## FDE profiles, verification, and discovery

The FDE account can edit a private draft profile at `/profile`, select
capabilities from the shared taxonomy, and publish once the profile is at least
70% complete. Profile edits use optimistic concurrency. Verification evidence
is stored in the local MinIO bucket and is visible only to the FDE and
authorized experts/admins; customers receive status summaries only. Experts
review submissions at `/experts/verifications`, while admins manage the
hierarchical taxonomy at `/admin/taxonomy`.

Signed-in users can search published profiles at `/engineers`. Filters cover
skills, domains, products, availability, region, timezone, and identity
verification. Results use cursor pagination and PostgreSQL full-text search.
The normal seed includes at least 320 synthetic engineers marked as synthetic;
their `.invalid` email addresses cannot receive mail.

`make load-test` runs a separate, Docker-backed test that seeds 10,000 profiles
and checks that warmed end-to-end discovery queries meet the 300 ms p95 target.
It is intentionally separate from `make check` because it creates a large
temporary database and takes longer than the ordinary test suite.

## Requirements and AI clarification

Customers create requirements from their organization workspace at
`/requirements`. The clarification assistant asks one question at a time,
supports skipped and edited answers, and creates a versioned four-part summary
for customer confirmation before expert validation. Experts assign themselves
from `/experts/requirements`, add section comments, and either validate the
requirement or request changes. State changes are audited; customer resources
are protected by organization checks and PostgreSQL row-level security.

The default `AI_PROVIDER=fake` works offline and labels its questions and
summaries as simulated AI. To enable Anthropic, set `AI_PROVIDER=anthropic` and
`ANTHROPIC_API_KEY` in `.env`, then recreate the API and worker containers.
`AI_API_KEY` remains a compatibility alias. Provider responses are validated
against structured schemas, taxonomy tags must refer to existing taxonomy IDs,
and per-organization AI usage is metered with a 200-request rolling daily
limit. The golden set contains 45 business problems and runs in `make check`;
run it alone with `make eval`.

The optional observability tools are available with:

```sh
docker compose --env-file .env -f infra/docker-compose.yml --profile observability up -d
```

Jaeger is at <http://localhost:16686>, Prometheus at
<http://localhost:9090>, and Grafana at <http://localhost:3001>. For API
telemetry export, set `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318`
in `.env` and recreate the API service. The default stack keeps telemetry
export disabled. To start the optional local Ollama service, use
`--profile ai-local`. The default
`AI_PROVIDER=fake` remains deterministic and visibly marked as simulated.
Anthropic is opt-in: set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env`,
then recreate the API and worker services. Never commit `.env`.

## Native local services (optional)

Docker Compose is the supported default. If you run PostgreSQL 16 with pgvector,
Redis, MinIO, and Keycloak natively, set these values in `.env` so host-run API
and web processes can reach them:

```dotenv
DATABASE_URL=postgresql+asyncpg://fdiq:<local-password>@localhost:5432/fdiq
REDIS_URL=redis://localhost:6379/0
S3_ENDPOINT_URL=http://localhost:9000
S3_PUBLIC_ENDPOINT_URL=http://localhost:9000
KEYCLOAK_URL=http://localhost:8080
KEYCLOAK_PUBLIC_URL=http://localhost:8080
SMTP_HOST=localhost
SMTP_PORT=1025
```

Enable the pgvector extension in that database and import
`infra/keycloak/realm-fdiq.json` into Keycloak. MinIO must have the configured
bucket (`S3_BUCKET`) and credentials (`S3_ACCESS_KEY`, `S3_SECRET_KEY`). Mailpit
is used for local SMTP; configure another SMTP server only if you intentionally
provide one.

## VS Code

Open the repository in VS Code and select **Reopen in Container** to use the
Python 3.12, Node, `uv`, and Docker-outside-of-Docker development container.
Tasks for bootstrap, checks, and tests are available from the task palette.
Run `make dev` in a terminal to start host hot reload; local API, worker, and
web launch configurations are also provided. To attach the debugger to
development containers, start the `dev-containers` profile:

```sh
docker compose --env-file .env -f infra/docker-compose.yml --profile dev-containers up -d --build
```

The attached API, worker, and web debug ports are 5678, 5679, and 9229.

## Troubleshooting

1. **A required port is occupied.** `make doctor` identifies the port. Stop
   the owning process or edit the corresponding host-side port mapping in
   `infra/docker-compose.yml`, then retry.
2. **Docker has too little memory.** Allocate at least 8 GiB in Docker Desktop
   settings. Keycloak and Next.js builds are particularly memory intensive.
3. **Apple Silicon image/platform errors.** Update Docker Desktop and ensure
   virtualization is enabled. The pinned upstream images provide arm64 builds;
   as a temporary diagnostic, set Docker Desktop's platform to
   `linux/arm64` rather than forcing amd64 emulation.
4. **WSL2 hot reload misses file changes.** Keep the repository in the WSL2
   Linux filesystem (not `/mnt/c`) and reopen it in the Dev Container. If
   needed, run the web dev server with polling enabled.
5. **Keycloak is slow on first start.** Allow a few minutes for its first JVM
   initialization; bootstrap waits for its health check before proceeding.
   Check `docker compose --env-file .env -f infra/docker-compose.yml logs keycloak`
   for startup errors before retrying.

## Local-first and simulated features

AI and demo data modes are documented in [docs/SIMULATED.md](./docs/SIMULATED.md).
Infrastructure defaults to local services; the only supported optional external
call is the Anthropic API when a developer explicitly configures a key.
