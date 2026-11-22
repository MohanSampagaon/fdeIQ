FDIQ local setup guide

Everything runs on your own machine in Docker. No cloud account is needed. The only optional external service is an AI model API key.

Status note. Today a fresh clone needs one extra step after make bootstrap: python3 scripts/repair_keycloak.py. This is because the Keycloak setup script does not yet create all the client scopes the app needs. Once that logic is moved into the bootstrap step (see "Known gaps"), the extra step is removed. Until then, follow the sequence below exactly.

1. Prerequisites
Tool	Notes
Docker Desktop (or Colima / Rancher Desktop)	Give Docker at least 8 GB of memory. On Windows use WSL2 and keep the repo inside the WSL filesystem.
Git	Any recent version.
VSCode	Optional. A dev container configuration is included.

Check the tools work before you start:

bash
docker --version
docker info          # must print details, not an error
git --version
2. Quick start (current, working sequence)
bash
git clone <repo-url> fdiq && cd fdiq
chmod +x scripts/*.sh
cp .env.example .env                    # skip if `make bootstrap` creates it for you
make doctor                             # checks Docker, memory and free ports
make bootstrap                          # builds, starts, migrates, seeds
python3 scripts/repair_keycloak.py      # temporary: creates missing Keycloak scopes

Then open http://localhost:3000 in a new private window and sign in.

The first bootstrap downloads several images and can take 10 to 20 minutes. Keycloak takes one to two minutes to become ready after its container starts.

Target sequence (once the known gaps are closed)
bash
git clone <repo-url> fdiq && cd fdiq
make doctor
make bootstrap
3. Services, addresses and local logins
Service	URL	Purpose
Web app	http://localhost:3000	The product
API docs	http://localhost:8000/docs	OpenAPI and Swagger
Keycloak	http://localhost:8080	Identity provider
Mailpit	http://localhost:8025	Catches all outgoing email
MinIO console	http://localhost:9001	Local file storage
Postgres	localhost:5433	Database (pgvector)
Redis	localhost:6379	Cache and background jobs

Product users (use the usernames, not email addresses):

Role	Username	Password
Customer	customer	Customer123!
FDE engineer	fde	Fde123456!
FDIQ expert	expert	Expert123!
Admin	admin	Admin123456!

Infrastructure logins: Keycloak admin admin / admin-local-password. MinIO minioadmin / minio-local-password, bucket fdiq-local.

These are local development credentials only. Never reuse them anywhere else. Seed commands refuse to run when ENVIRONMENT=production.

4. Daily commands
bash
make up            # start everything
make down          # stop (keeps data)
make reset         # wipe ALL local data, then run `make bootstrap` again
make check         # lint, type checks and tests before committing
make doctor        # environment checks

# logs for one service
docker compose --env-file .env -f infra/docker-compose.yml logs api --tail 50
docker compose --env-file .env -f infra/docker-compose.yml ps

make reset deletes the Keycloak database. After a reset, run make bootstrap and python3 scripts/repair_keycloak.py again.

5. When something goes wrong

Work through this order:

make doctor: Docker running, memory, free ports.
docker compose --env-file .env -f infra/docker-compose.yml ps: every service running or healthy.
Read the log of the failing service (see command above).
make reset && make bootstrap (and the repair script): a clean restart.
Ask the team, with the exact error text and the last 30 to 50 log lines.
Login or API checks (copy and paste)

Does Keycloak accept each scope?

bash
for s in openid email profile offline_access; do echo "== $s"; curl -s -D - -o /dev/null "http://localhost:8080/realms/fdiq/protocol/openid-connect/auth?client_id=fdiq-web&response_type=code&redirect_uri=http://localhost:3000/api/auth/callback/keycloak&scope=$s" | grep -i "^location" | cut -c1-150; done

No output for a scope means it is accepted. A line containing error=invalid_scope names the scope that is rejected.

Important: a 302 response from Keycloak does not mean success. Always read the Location header. A URL containing error= means failure.

6. Known issues and fixes
Symptom	Cause	Fix
Permission denied running ./scripts/doctor.sh	Script not executable	chmod +x scripts/*.sh, then git update-index --chmod=+x scripts/*.sh and commit
docker: command not found	Docker Desktop not installed, never launched, or not on PATH	Install it, open the app once, open a new terminal. If needed: export PATH="$HOME/.docker/bin:/usr/local/bin:$PATH"
Docker daemon is unavailable	Docker Desktop is not running	Open Docker Desktop, wait for "Engine running", check docker info
macOS says it "could not verify Docker is free of malware"	Gatekeeper	Check spctl -a -vv /Applications/Docker.app. If accepted, use System Settings, Privacy and Security, Open Anyway. If rejected, reinstall. On a managed Mac ask IT
403 Forbidden pulling images from cloudfront.docker.com	Company VPN, proxy or firewall	Try another network, ask IT to allow Docker registries, or configure a registry mirror
401 UNAUTHORIZED pulling quay.io/minio/minio	MinIO stopped publishing community images; quay denies pulls	Use cgr.dev/chainguard/minio (server) and cgr.dev/chainguard/minio-client (client). For production use cloud storage
Container unhealthy with curl: command not found	Minimal images have no curl or shell	Remove the MinIO healthcheck; use ["CMD","/mailpit","readyz"] for Mailpit; depend on MinIO with condition: service_started
minio-init fails with /bin/sh: no such file	Minimal client image has no shell	Run mc directly with MC_HOST_local and command: ["mb","--ignore-existing","local/${S3_BUCKET}"], and put the container on the same Docker network as MinIO
API crashes with No module named 'mypy_boto3_s3'	A typing-only package imported at runtime	Import it under if TYPE_CHECKING: with from __future__ import annotations
Login: "There is a problem with the server configuration", log shows UntrustedHost	Auth.js does not trust localhost	Set AUTH_TRUST_HOST=true and AUTH_URL=http://localhost:3000 in .env and pass them to the web service
Login loops back with invalid_scope for email or profile	The fdiq realm was created without Keycloak's standard client scopes	Run python3 scripts/repair_keycloak.py
Login succeeds, page fails, API returns 401	The access token has no sub (and no roles) because the basic and roles scopes are missing	Run python3 scripts/repair_keycloak.py
InvalidCheck: state value could not be parsed in the web log	Stale login cookies	Use a new private window or clear cookies for localhost
7. How the pieces fit (read this before debugging login)
The browser reaches Keycloak at http://localhost:8080. The containers reach it at http://keycloak:8080. Tokens carry the browser address as their issuer (http://localhost:8080/realms/fdiq).
The API validates the issuer from KEYCLOAK_PUBLIC_URL and fetches signing keys from KEYCLOAK_URL (the internal address).
A valid token for the API must have: issuer http://localhost:8080/realms/fdiq, audience fdiq-api, and the claims exp, iat, iss, aud, sub. Roles come from realm_access.roles.
The API returns the same generic 401 message for every token failure. Use the checks above, or run the token decode snippet in section 8, to see the real reason.
8. What lives where (important for new machines and CI)
Item	Stored in	Survives make reset?	Works on a fresh clone?
MinIO image, healthchecks, bucket step, AUTH_* settings	Repository files	Yes	Yes, if committed and in .env.example
Keycloak scopes, audience mapper, user roles	Keycloak's database	No	Only after the repair script runs (or the setup script is fixed)
Seeded users and demo data	Databases	No	Yes, created by make bootstrap
Inspect a real token and test the API
bash
# in the repo root; uses the repair script's admin login settings
python3 scripts/repair_keycloak.py     # re-applies scopes, mappers and audience; safe to rerun

If login still fails after the repair script, check the API log for the real reason:

bash
docker compose --env-file .env -f infra/docker-compose.yml logs api --since 5m | grep -i -E "jwt|issuer|audience|sub|claim|invalid"
9. New machine, CI and cloud

New developer machine: install Docker and Git, clone, run the quick start in section 2. No manual Keycloak steps beyond the repair script (until the known gaps are closed).

CI: run a fresh make bootstrap plus a login-and-API check on a clean runner. A CI job that fails on a missing sub or audience would have caught every login problem listed above.

Cloud deployment (not yet done):

Use your cloud's object storage instead of MinIO.
Set the real public URLs for AUTH_URL and the Keycloak hostname. Do not rely on AUTH_TRUST_HOST=true for a real deployment.
Replace all seeded passwords and keep secrets in a secret manager.
Run realm setup as code at deploy time, not by hand.
Complete Phase 6 (hardening and launch readiness) in the build plan first.
10. Known gaps (to close next)
Move the logic of scripts/repair_keycloak.py into the idempotent Keycloak setup that make bootstrap runs, so a fresh clone needs no extra step.
Add make diagnose: container health, then a token request for the seeded customer, decode of iss, aud, sub and roles, a call to GET /api/v1/organizations, and the real failure reason on error.
Log the underlying JWT exception at WARNING level in the API, while keeping the 401 response generic.
Make make bootstrap end with the same login-and-API check.
Add a CI job that runs a fresh bootstrap plus the diagnose check.
Add a test that fails if tokens lack sub or the expected audience.

When these are done, update section 2 and delete the status note at the top.