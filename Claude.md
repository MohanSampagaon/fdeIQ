# FDIQ engineering rules

## Product
FDIQ helps businesses describe a problem, get it shaped into a validated requirement, discover Forward Deployed Engineers (FDEs), and assemble PODs (small teams). Three user types sign in: Customers, FDEs (maintain their own profile), and FDIQ staff (Experts validate requirements and verify engineers; Admins manage the platform).
Out of scope for now: pricing, payments, billing, contracts, investor dashboards. Do not add them.

## Stack (decided)
- apps/api: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (async) + Alembic, PostgreSQL 16 + pgvector, Redis, arq (background jobs). Managed with `uv`.
- apps/web: Next.js (App Router) + TypeScript strict, Tailwind with design tokens, TanStack Query, react-hook-form + Zod, next-intl, Auth.js (OIDC).
- Identity: OIDC. Keycloak in local/dev; API validates JWTs via JWKS and never trusts the frontend for authorization.
- Storage: S3-compatible (MinIO locally). Email: SMTP (Mailpit locally).
- Contracts: FastAPI publishes OpenAPI 3.1; the web client is generated from it (never hand-write API types).
- Everything runs via Docker. No cloud-specific SDKs in domain code; put them behind interfaces.

## Local-first (hard requirement)
- All infrastructure (database, cache, identity, object storage, email, workers, observability) runs locally in docker-compose. No feature may require a cloud account to run or test. The only permitted external call is the AI model API, and only when the developer supplies a key.
- External integrations are chosen by env vars with local defaults: `AI_PROVIDER` (anthropic | ollama | fake; when no key is configured, fall back to fake with a visible simulated-AI label so the stack still boots), `EMBEDDINGS_PROVIDER` (local on-device ONNX via fastembed | fake | remote), SMTP -> Mailpit, S3 endpoint -> MinIO, OIDC -> Keycloak with seeded local users. Cloud providers are opt-in.
- `.env.example` must boot the full stack unchanged. Config is validated at startup and fails fast with a plain-language message.
- Provide and keep working: `make bootstrap` (first run, end to end), `make up`, `make down`, `make reset` (wipe volumes), `make seed`, `make doctor` (checks Docker, memory, free ports), `make dev` (infra in Docker, api/web on the host with hot reload), `make check`.
- Seed commands and local users are dev-only and must refuse to run when `ENVIRONMENT=production`.
- Images are multi-arch (amd64 and arm64). All tests run offline using the fakes.

## Architecture rules
- Modular monolith. Modules in `apps/api/src/fdiq/<module>/` each with `router.py`, `service.py`, `repo.py`, `models.py`, `schemas.py`. Routers hold no business logic; services never import FastAPI; repos are the only code that touches SQLAlchemy sessions.
- Modules: identity, orgs, taxonomy, fde, requirements, ai, matching, pods, shortlist, experts, notifications, audit.
- AI is provider-agnostic: `LLMProvider` and `EmbeddingProvider` interfaces, a Claude implementation, and a deterministic fake for tests. Prompts live in `apps/api/src/fdiq/ai/prompts/` as versioned files, with golden-set evals in `apps/api/evals/`.
- AI output is always schema-validated structured output. The AI may rank and explain; it may never invent engineers, skills or projects. Every recommendation must reference real database IDs. Anything AI-generated is labelled as such in the UI and the API.
- Authorization: one policy module (`fdiq/identity/policy.py`), checked in services. Every customer resource is scoped by `org_id`. Add Postgres row-level security as defence in depth for org-scoped tables.
- All writes that users can edit concurrently use optimistic concurrency (`version` column, `If-Match`).
- Errors use RFC 9457 problem+json. List endpoints use cursor pagination. POSTs that create things accept an `Idempotency-Key`.
- Soft-delete only where history matters; every state change on requirements, validations, verifications and PODs writes an `audit_log` row.

## Quality bar (a task is not done until all are true)
- `make check` passes: ruff, ruff format, pyright (strict), pytest, eslint, tsc, vitest.
- Unit tests for services; integration tests against real Postgres via testcontainers; Playwright e2e for the critical journeys; axe accessibility checks on every page.
- WCAG 2.2 AA, keyboard-complete, visible focus, reduced-motion respected, logical CSS properties (RTL-ready), no hard-coded strings (use i18n), dates and times locale- and timezone-aware.
- Security: OWASP ASVS Level 2 as the target. Validate all input, strict CSP and security headers, rate limiting, no secrets in the repo, no PII in logs, dependency and image scanning in CI.
- Observability: OpenTelemetry traces/metrics/logs, structured JSON logs with request IDs, `/healthz` and `/readyz`.
- Migrations are reversible, reviewed, and run as a separate job, never on app start.

## Working agreements
- Plan first. For any task bigger than one file, write a short plan and wait if anything is ambiguous. Ask me when blocked instead of guessing.
- Small commits, Conventional Commits, one concern per commit. Record significant decisions as ADRs in `docs/adr/`.
- Never fake an integration silently. If something is simulated, name it `Fake*`/`Simulated*`, label it in the UI, and list it in `docs/SIMULATED.md`.
- Synthetic seed data must be flagged `is_synthetic=true` and must never ship to production.
- Do not add dependencies without a one-line justification in the PR/commit message. Pin versions.
- Match the prototype's design language (tokens, type, spacing, card patterns) from `docs/prototype/fdiq-v2.html`, but build real reusable components, not copies of its markup.