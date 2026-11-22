# Simulated and synthetic local features

This file records intentional local-development fakes so they are not confused
with production integrations.

| Feature | Local behavior | Label or safeguard |
|---|---|---|
| AI clarification (`AI_PROVIDER=fake`) | Deterministic response; does not call an AI service | API response contains `simulated: true`; web displays “Simulated AI” |
| Embeddings (`EMBEDDINGS_PROVIDER=fake`) | Deterministic SHA-256-derived vector for local tests | Provider is explicitly named `FakeEmbeddingProvider` |
| Demo organization and welcome record | Synthetic example for a fresh local workspace | Both rows use `is_synthetic=true`; seeding refuses `ENVIRONMENT=production` |
| Email | SMTP sent to local Mailpit | No external SMTP service is contacted by default |
| Object storage | S3-compatible API at local MinIO | No cloud storage SDK or account is required |

Real AI is opt-in through `AI_PROVIDER=anthropic` and a developer-supplied
`AI_API_KEY`. The key must remain in the untracked local `.env` file.
