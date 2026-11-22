FDIQ tech stack and components

Two kinds of entries below. Confirmed items were seen in your running setup (logs, container list, source files). Specified items were required by the build prompts (CLAUDE.md and the phase prompts), so they should be in the repo, but check them with the commands at the end before quoting versions.

1. Runtime architecture
Browser
   |
   v
Web (Next.js + Auth.js)  ---- sign-in redirect ---->  Keycloak (OIDC)
   |                                                      |
   | Bearer token                                         | signing keys (JWKS)
   v                                                      v
API (FastAPI)  <---------- validates token -------------- 
   |        \
   |         \----> Redis <---- Worker (background jobs)
   |
   +----> PostgreSQL (+ pgvector)
   +----> Object storage (S3 API)
   +----> Email (SMTP)
   +----> AI model (Anthropic API, local model, or fake)
2. Confirmed components (seen in your setup)
Application
Layer	Technology	Version / detail
Frontend framework	Next.js (React), App Router	16.4.6
Frontend auth	Auth.js (NextAuth v5) with Keycloak OIDC provider	server-side session cookies
Backend framework	FastAPI	Python 3.12
Token verification	PyJWT	2.10.1, RS256, issuer and audience checks
HTTP client (API)	httpx	async
Data validation	Pydantic	v2 (model_validate)
Object storage client	boto3	S3 API, with mypy_boto3_s3 typing stubs (dev only)
Background jobs	Separate worker container	job library per the build prompts
Infrastructure (Docker Compose)
Component	Image	Local port
Database	pgvector/pgvector:0.8.0-pg16 (PostgreSQL 16 + pgvector)	5433
Cache and job queue	redis:7.4.2-alpine	6379
Identity provider	quay.io/keycloak/keycloak:26.1.4	8080
Object storage (local)	cgr.dev/chainguard/minio	9000 (API), 9001 (console)
Storage bucket setup	cgr.dev/chainguard/minio-client	one-off container
Email catcher (local)	axllent/mailpit:v1.22.3	1025 (SMTP), 8025 (web UI)
DB initialisation	one-off db-init container	creates roles, grants, extensions
API	built from apps/api	8000
Worker	built from apps/api	none
Web	built from apps/web	3000
Authentication flow (as implemented)
OIDC authorization code flow: browser to Keycloak, back to http://localhost:3000/api/auth/callback/keycloak.
Realm fdiq, client fdiq-web, requested scopes openid email profile offline_access.
Access token must carry iss, aud (fdiq-api), exp, iat, sub. Roles are read from realm_access.roles.
The API fetches signing keys from http://keycloak:8080/realms/fdiq/protocol/openid-connect/certs and expects issuer http://localhost:8080/realms/fdiq.
3. Specified components (from the build prompts; verify in the repo)
Backend
Purpose	Technology
Language and tooling	Python 3.12, uv for packages
ORM and migrations	SQLAlchemy 2.x (async) and Alembic
Settings	pydantic-settings, validated at startup
Background jobs	arq (Redis-based, async)
Search	PostgreSQL full-text search plus pgvector similarity
Embeddings	EmbeddingProvider interface: local on-device model (fastembed/ONNX), fake, or remote
AI model	LLMProvider interface: anthropic (needs ANTHROPIC_API_KEY), ollama (local), fake (tests and fallback)
API style	REST, OpenAPI 3.1, versioned under /api/v1, cursor pagination, problem+json errors
Streaming	Server-sent events for the clarification chat
Observability	OpenTelemetry, structured JSON logs, /healthz and /readyz
Frontend
Purpose	Technology
Language	TypeScript (strict)
Styling	Tailwind CSS with design tokens ported from the prototype
Data fetching	TanStack Query, with an API client generated from the OpenAPI spec
Forms and validation	react-hook-form and Zod
Internationalisation	next-intl
Fonts	Instrument Serif (headings) and Hanken Grotesk (body)
Quality, security and delivery
Purpose	Technology
Python lint, format, types	ruff, pyright (strict)
JS lint, format, types	eslint, prettier, tsc
Unit and integration tests	pytest with testcontainers (real Postgres), Vitest
End-to-end and accessibility	Playwright and axe
Load testing	k6
CI	GitHub Actions
Security scanning	CodeQL, Trivy (images), pip-audit, npm audit, gitleaks, OWASP ZAP baseline
Commit and review hygiene	Conventional Commits, pre-commit hooks, CODEOWNERS, dependency update bot
Task runner	Make (bootstrap, up, down, reset, doctor, check, and more)
Editor support	VSCode dev container, launch and task configurations
Authorization and data rules
One central policy module checks permissions in the service layer. Every customer record is scoped by organisation, with Postgres row-level security as a second line of defence.
Roles: customer, FDE, expert, admin.
Audit log for every state change on requirements, validations, verifications and PODs.
4. Local versus production
Concern	Local (today)	Production (suggested)
Database	Postgres container	Managed PostgreSQL with pgvector, backups and point-in-time recovery
Cache and jobs	Redis container	Managed Redis
File storage	MinIO (Chainguard image)	Cloud object storage (S3, Google Cloud Storage or Azure Blob). MinIO's community edition is no longer maintained
Email	Mailpit	A real SMTP or email delivery service
Identity	Keycloak with seeded users	Keycloak with managed database and real hostname, or a managed OIDC provider
AI model	fake unless a key is set	anthropic with a managed secret
Secrets	.env file	Secret manager
Hosting	Docker Compose	Containers on any cloud (Kubernetes or a managed container service)
5. Prototype (reference only)

The visual prototype (fdiq-v2.html) is a single HTML file with vanilla JavaScript and CSS, Google Fonts, and browser local storage. It contains simulated logic and sample data, and exists only as a design and behaviour reference.

6. Check the real versions in your repo
bash
# Backend
cat apps/api/pyproject.toml | sed -n '1,80p'

# Frontend
cat apps/web/package.json | sed -n '1,80p'

# Containers actually running, with images
docker compose --env-file .env -f infra/docker-compose.yml ps --format 'table {{.Service}}\t{{.Image}}'