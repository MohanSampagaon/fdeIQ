# FDIQ production build kit

Stack: **Python FastAPI** + **Next.js (React, TypeScript)** + **PostgreSQL** · cloud-neutral (Docker) · roles: customers, FDE engineers, FDIQ experts/admins.

## How to use this in VSCode

1. Create an empty repo `fdiq/`. Save the prototype file as `docs/prototype/fdiq-v2.html` (it is the visual and behavioural reference).
2. Paste **Part 1** into a file named `CLAUDE.md` at the repo root (works as the rules file for Claude Code; for GitHub Copilot save the same text as `.github/copilot-instructions.md`).
3. Open your agent (Claude Code extension, or Copilot agent mode) and paste **Part 2** first. It produces the architecture and backlog and **stops for your approval**. Do not skip this.
4. Then run **Part 3** one phase at a time. Review, run the tests, commit, then start the next phase. A single giant prompt for the whole product will fail; phased work with acceptance criteria will not.

## Run everything locally (requirement)

All infrastructure runs on your machine: database, cache, identity, file storage, email and background workers, started by Docker with one command. You need only Docker, Git and VSCode, with no cloud account. The one external service is the AI model: add your API key (for example Anthropic) for real AI answers, or leave it out and the app falls back to a simple built-in mode so everything still starts. `make bootstrap` brings up the whole product with seeded users and data.

**Machine:** Docker Desktop (or Colima / Rancher Desktop) with at least 8 GB RAM allocated; a 16 GB laptop is comfortable (Keycloak is the heaviest container). On Windows use WSL2. Apple Silicon and Intel both work (multi-arch images). Optional: VSCode "Dev Containers" extension.

| Service | Local URL | Purpose |
|---|---|---|
| Web (Next.js) | http://localhost:3000 | The product |
| API (FastAPI) | http://localhost:8000/docs | OpenAPI and Swagger |
| Keycloak | http://localhost:8080 | Local identity provider |
| Mailpit | http://localhost:8025 | Catches all outgoing email |
| MinIO console | http://localhost:9001 | Local file storage |
| Postgres | localhost:5433 | Database (pgvector) |

Seeded local logins (development only, refused in production): `customer@fdiq.local`, `fde@fdiq.local`, `expert@fdiq.local`, `admin@fdiq.local`. The shared dev password is set in `.env.example`.

Infrastructure is always local. The only external call is the AI model, chosen by `AI_PROVIDER=anthropic|ollama|fake`: set `ANTHROPIC_API_KEY` in `.env` for real AI, or use `ollama` for a free local model; with no key it falls back to `fake` (labelled as simulated) so the app still boots. Search embeddings use `EMBEDDINGS_PROVIDER=local` (on-device model, no key). Email goes to Mailpit, files to MinIO, sign-in to Keycloak with seeded users (Google and Microsoft sign-in only switch on if you add client IDs).

---

## Part 1: `CLAUDE.md` (repo rules, paste verbatim)

```markdown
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
```

---

## Part 2: Kickoff prompt (paste first, then wait for approval)

```text
You are a principal engineer joining a new product. Read CLAUDE.md fully, then open docs/prototype/fdiq-v2.html and study its screens, data model (JSDoc typedefs), service layer (Services.*), user actions (the A object) and design tokens. The prototype is a throwaway reference: its logic is keyword-rule simulation and its data is sample data.

Do NOT write application code yet. Produce, in this order:

1. docs/ARCHITECTURE.md: context diagram, container diagram (Mermaid), module boundaries, request flow for the three core journeys (requirement → clarification → validation; discovery → shortlist/compare; recommendation → POD → expert review), auth/tenancy model, AI architecture (retrieval + scoring + LLM explanation, guardrails, evals), data flow for PII, deployment topology that stays cloud-neutral (Docker images, Helm/Kustomize base, env-based config).
2. docs/DATA_MODEL.md: full relational schema with an ER diagram, indexes, constraints, enum/state machines (requirement status, validation status, verification status, POD status), pgvector usage, full-text search design, multi-tenancy columns, audit design, retention and deletion rules.
3. docs/API.md: resource list, endpoints (v1), request/response shapes, error model, pagination, auth scopes per role, SSE for streaming the clarification chat.
4. docs/SECURITY.md: threat model (STRIDE) for the AI features (prompt injection, data leakage between orgs, over-trusting model output), OWASP ASVS mapping, secrets and key management, GDPR basics (export, delete, consent, data residency options).
5. docs/BACKLOG.md: epics → stories with acceptance criteria and estimates, grouped into the six phases below, plus a risk register and a list of open questions for me.
6. docs/adr/0001..000N: ADRs for each major decision (modular monolith, Postgres+pgvector, arq vs alternatives, Keycloak, Next.js BFF session pattern, OpenAPI-generated client, RLS).

Gap analysis: list everything in the prototype that is simulated, everything the product needs that the prototype does not show (FDE portal, expert queue, verification workflows, notifications, audit, admin), and everything you recommend we cut or defer.

End with the open questions you need answered. Then STOP and wait for my approval.
```

---

## Part 3: Phase prompts (run one at a time, in order)

### Phase 0: Foundations (local-first)

```text
Implement Phase 0 from docs/BACKLOG.md. Hard requirement: on a fresh clone, with only Docker, Git and VSCode installed and no cloud accounts, a developer runs `make bootstrap` and has the whole infrastructure and product running locally with seeded users and data. A real AI key is optional.

Repo and tooling
- Monorepo: apps/api, apps/web, packages/ (shared lint configs), infra/, docs/, .github/, .devcontainer/, .vscode/.
- infra/docker-compose.yml with profiles. core: postgres (pgvector, host port 5433), redis, keycloak (dev realm import with roles customer, fde, expert, admin and four seeded users), minio (with bucket auto-created), mailpit, api, worker, web. observability (optional): otel-collector + a local trace/metrics UI. ai-local (optional): ollama. Use healthchecks and depends_on conditions so startup order is reliable.
- Dockerfiles: multi-stage, non-root, pinned base images, multi-arch (amd64/arm64), healthchecks, hot-reload dev targets with bind mounts.
- Makefile: bootstrap, up, down, reset, migrate, seed, dev, doctor, check, test, e2e, gen-client. `make bootstrap` = create .env from .env.example if missing, build, start, run migrations as a one-off job, import the Keycloak realm, seed demo data (is_synthetic=true), then print the URLs and seeded logins.
- `make doctor`: verifies Docker and Compose versions, allocated memory (warn below 8 GB), free ports (3000, 8000, 8080, 8025, 9000, 9001, 5433, 6379), and prints the fix for each problem.
- `.env.example`: complete, commented, boots unchanged. Settings via pydantic-settings, validated at startup.
- VSCode: .devcontainer (Python 3.12, Node LTS, uv, docker-outside-of-docker), .vscode/extensions.json, settings.json (ruff, pyright, eslint, prettier, format on save), launch.json (debug API, worker and Next.js; attach to the containers), tasks.json (bootstrap, check, test).
- README: a 10-minute quick start, the URL/login table, an optional section for running Postgres 16 with pgvector, Redis, MinIO and Keycloak natively without Docker (which env vars to set), troubleshooting for the five most likely failures (ports in use, low Docker memory, Apple Silicon image issues, WSL2 file watching, Keycloak slow first start).

API and web skeletons
- API: app factory, config, structured JSON logging, OpenTelemetry, /healthz and /readyz (checks DB, Redis, storage), problem+json errors, request IDs, async DB sessions, Alembic baseline, arq worker skeleton, provider interfaces for LLM, embeddings, email and storage with the local implementations wired in.
- Web: Next.js with the prototype's design tokens (light and dark, Instrument Serif and Hanken Grotesk, spacing, radii), base components (Button, Input, Select, Chip, Card, Dialog, Tabs, Toast, EmptyState, Skeleton), app shell with top navigation, i18n wiring (English only for now), generated API client pipeline, a working login through Keycloak.

CI and hygiene
- GitHub Actions: lint, typecheck, unit and integration tests (testcontainers), image build, Trivy scan, CodeQL, pip-audit, npm audit, gitleaks, OpenAPI breaking-change check. Pre-commit hooks, Conventional Commits check, CODEOWNERS, PR template, dependency update bot.

Acceptance
- Fresh clone to running product in under 10 minutes on a 16 GB laptop, excluding downloads.
- Log in as each of the four seeded roles and see the role-appropriate home page.
- `make check` is green; CI is green on a trivial PR.
- After the first bootstrap, with AI_PROVIDER=fake, disconnect the network: everything still works end to end. With a valid key, real AI answers work.
- `make reset && make bootstrap` returns to a clean working state.
Write tests for all of it.
```

### Phase 1: Identity, organisations, roles, audit

```text
Implement Phase 1.
- OIDC login via Keycloak (local username and password for the seeded users works with no external accounts; Google and Microsoft sign-in switch on only when client IDs are set in .env), Auth.js on the web with httpOnly session cookies (BFF pattern: the browser never holds the API token), API JWT validation via JWKS, token refresh, logout.
- Models: user, organization, membership (roles inside an org: owner, member), platform roles (fde, expert, admin) from token claims. Organization onboarding flow for new customers; invite teammates by email.
- Central policy module + RLS on org-scoped tables; tests proving one org can never read another's data (including via search, AI endpoints and exports).
- audit_log with actor, action, entity, before/after (redacted), request ID; admin view to browse it.
- Account settings: profile, language/timezone, notification preferences, data export request, account deletion request.
Acceptance: e2e journeys for sign-up, sign-in, invite, role-restricted pages (customer vs fde vs expert vs admin), negative authorization tests for every endpoint added so far.
```

### Phase 2: Taxonomy, FDE profiles, discovery, verification

```text
Implement Phase 2.
- taxonomy module: hierarchical capabilities (skills, domains, products, roles) with synonyms and admin management. Replace the prototype's keyword TAX with this.
- fde module: FDE self-service profile (headline, bio, location + timezone, languages, skills with proficiency and evidence, products, projects portfolio, availability and capacity, engagement preferences), drafts vs published, profile completeness score.
- verification module: three tracks (identity, skills assessment, product credential), each with state (not_started, pending, verified, rejected, expired), evidence upload to object storage, reviewer, expiry and re-verification. Experts/admins work a verification queue. Customers see only the verified/self-declared/pending status, never the evidence.
- Discovery API + UI (port the prototype's Engineers page): full-text + filter facets (skills, domains, products, availability, region/timezone, verified-only), sorting, cursor pagination, URL-synced filters, skeleton loading, empty states. Project summaries on cards as in the prototype.
- Synthetic seed generator (is_synthetic=true) producing 300+ varied, realistic engineers across regions and domains.
Acceptance: p95 search under 300 ms on 10k profiles (add a load test), accessibility checks pass, FDE can complete and publish a profile end to end, expert can verify it, customer sees the badge change.
```

### Phase 3: Requirements, AI clarification, validation

```text
Implement Phase 3.
- requirements module: create, resume, edit, archive; versioned summaries; optimistic concurrency; attachments.
- ai module: LLMProvider interface with implementations chosen by AI_PROVIDER: `anthropic` (the intended default for real use; needs ANTHROPIC_API_KEY), `ollama` (optional local open model) and `fake` (deterministic; used in tests and as the fallback when no key is set), prompt files with versions, structured outputs validated by Pydantic, token/cost/latency logging per org, per-org rate limits, retry/timeouts/circuit breaker, prompt-injection defences (user text always passed as data, never as instructions; output validated; no tool access to other orgs' data).
- Clarification engine: asks one question at a time, chosen from the taxonomy and the answers so far (not a fixed list), streams via SSE, supports skip and edit-earlier-answer, extracts capability tags mapped to real taxonomy IDs with confidence, drafts the four-part summary (problem, outcome, scope/systems, constraints/timeline).
- Status machine: clarifying → summary_review → confirmed → in_validation → validated | changes_requested. Editing a confirmed summary reopens review.
- Expert validation queue: assignment, SLA timers, inline comments on the summary, approve / request changes, customer notified by email and in-app.
- Port the prototype's Requirements, Requirement detail (conversation, progress timeline, editable summary) screens.
- Evals: a golden set of 40+ realistic business problems across domains with expected capability extraction; CI fails if quality drops below the agreed threshold.
Acceptance: Playwright journey from vague problem to validated requirement; evals checked in and passing; all AI output labelled; no cross-org leakage tests pass.
```

### Phase 4: Matching, shortlist, compare, PODs

```text
Implement Phase 4.
- matching module: hybrid retrieval (hard filters + full-text + pgvector similarity of requirement vs profile/project embeddings) then a transparent weighted score (capability overlap, domain fit, verification level, availability, timezone overlap). Return per-factor breakdown. The LLM only writes a short grounded explanation per match from retrieved facts. Store embeddings via a background job; re-embed on profile change. EMBEDDINGS_PROVIDER=fake|local, where local runs an on-device ONNX model via fastembed with no API key.
- POD recommendation: choose complementary engineers covering the requirement's capabilities with role assignment and gap analysis (extend the prototype's greedy cover with constraints: size, availability overlap, verified-only toggle).
- shortlist (private notes), compare (up to 3, side by side, shareable inside the org), POD builder (create, rename, roles, add/remove, coverage + gaps, save, version history, link to requirement, duplicate).
- Port the prototype's Recommended, Shortlist, Compare and POD screens including card interactions.
Acceptance: golden-set match quality tests; explanation text never contains a fact absent from the database (automated check); POD edits are concurrency-safe; e2e journey requirement → recommendation → POD → save → reopen.
```

### Phase 5: Expert help, introductions, notifications

```text
Implement Phase 5.
- Expert help: request from any requirement, POD or engineer; threaded messages; assignment; status; attachments; internal-only expert notes.
- Expert-mediated introduction request from a customer to an FDE or POD; FDE accepts/declines/proposes times; staff see the full trail. No pricing, contracts or payments.
- FDE portal: inbox, availability calendar, profile health, verification status.
- Notifications: in-app + email (SMTP, templates with i18n, unsubscribe and per-type preferences), delivered by arq with retries and dead-letter handling.
- Admin console: users, orgs, taxonomy, verification and validation queues, audit log, feature flags, AI usage and cost per org.
Acceptance: end-to-end journeys for each role; notification delivery tested with Mailpit; admin actions all audited.
```

### Phase 6: Hardening and launch readiness

```text
Implement Phase 6.
- Performance: load tests (k6) for search, matching, SSE chat; DB index review with EXPLAIN evidence; caching with explicit invalidation; Web Vitals budget (LCP < 2.5 s on mid-range mobile).
- Security: run through docs/SECURITY.md checklist, fix findings, add security headers/CSP tests, dependency and image scans blocking in CI, secrets scanning, DAST baseline (ZAP) in CI, authorization test matrix generated for every endpoint x role.
- Reliability: graceful shutdown, timeouts everywhere, back-pressure on AI calls, backup/restore and PITR documented and rehearsed, migration rollback rehearsal, zero-downtime deploy notes.
- Cloud-neutral deploy: Helm chart (or Kustomize base) with HPA, PDB, probes, resource limits, network policies, config via env/secrets; document how to map to GCP, AWS and Azure without code changes.
- Compliance basics: data export and deletion jobs tested, consent records, cookie policy, data-processing documentation, data-residency options.
- Docs: runbooks (incident, AI provider outage, DB failover), on-call guide, SLOs and alerts, onboarding guide, API reference, contribution guide.
- Launch checklist with explicit go/no-go criteria and a list of known gaps.
Acceptance: every checklist item has evidence (link to test, dashboard, or doc). Produce docs/LAUNCH_READINESS.md.
```

---

## Appendix A: Core data model (starting point for the agent to refine)

| Area | Entities |
|---|---|
| Identity | user, organization, membership, platform_role, invite, consent_record |
| Taxonomy | capability (type: skill/domain/product/role, parent_id), capability_synonym |
| FDE | fde_profile, fde_capability (proficiency, evidence_url), fde_project, fde_availability, fde_language |
| Verification | verification_check (track, status, reviewer_id, expires_at), verification_evidence |
| Requirements | requirement, requirement_message, requirement_answer, requirement_summary (versioned), requirement_capability (confidence, source: ai/user), requirement_attachment |
| Validation | validation_request (status, assignee, sla_due_at), validation_comment |
| Matching | embedding (owner_type, owner_id, vector), match_result (requirement_id, fde_id, score, breakdown jsonb, explanation, model_version) |
| Teams | pod, pod_member (role), pod_version, shortlist_item (note), comparison |
| Support | help_request, help_message, introduction_request |
| Platform | notification, notification_preference, audit_log, ai_usage_log, feature_flag, job_run |

## Appendix B: Definition of done (every story)

1. Acceptance criteria met and demonstrated.
2. Tests written (unit, integration, e2e where a journey changes) and passing in CI.
3. Authorization tests for every new endpoint, per role.
4. Accessibility and i18n checks pass.
5. Telemetry added (trace, metrics, structured logs) and no PII logged.
6. OpenAPI updated, client regenerated, docs and ADRs updated.
7. Anything simulated is labelled and listed in `docs/SIMULATED.md`.
