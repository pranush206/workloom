# Deployment guide

This covers running WorkLoom outside the local `docker compose` dev setup. Read
[README.md](../README.md) first for what's actually verified vs. implemented-but-unconfigured.

## Production topology

```
Internet → reverse proxy (TLS termination) → web (Next.js) + api (FastAPI)
                                                       ↓
                                        Postgres (pgvector) · Redis · worker(s) · AI provider
```

- **Reverse proxy**: terminate TLS here (nginx, Caddy, or your cloud LB). Set `APP_ENV=production`
  so cookies get `Secure`; serve the app only over HTTPS in production.
- **web**: build with `npm run build && npm run start` instead of `npm run dev` — the dev server
  used in local docker-compose is not meant for production traffic.
- **api**: run with a production ASGI setup, e.g. `uvicorn app.main:app --host 0.0.0.0 --port 8000
  --workers <N>` behind the proxy, or Gunicorn with `uvicorn.workers.UvicornWorker`.
- **worker**: run `rq worker --with-scheduler --url $REDIS_URL ingestion` as its own long-running
  process/container — `--with-scheduler` is required (see Stage 2 README notes) or retries silently
  never fire. Run `python -m app.jobs.reconcile` once before the worker starts after any deploy or
  restart, to requeue anything orphaned by the previous process being killed.
- **Postgres**: must be `pgvector/pgvector:pg<version>` (or any Postgres with the `vector` extension
  installed) — a stock `postgres` image will fail migrations at `CREATE EXTENSION vector`.
- **Object storage**: set `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/`S3_SECRET_KEY` to a real S3 or
  S3-compatible bucket. Local filesystem storage (the dev default) does not survive a container
  being recreated and must not be used in production.

## Required environment variables

See `.env.example` for the full list with comments. At minimum, production needs:

| Variable | Why |
|---|---|
| `APP_ENV=production` | Enables `Secure` cookies and HSTS |
| `SECRET_KEY` | Real random value — `openssl rand -base64 48`. Rotating it invalidates all sessions. |
| `DATABASE_URL`, `REDIS_URL` | Point at your managed/production instances, not the dev containers |
| `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/`S3_SECRET_KEY`/`S3_BUCKET` | Document storage — required, local filesystem is dev-only |
| `FRONTEND_BASE_URL` | Exact public URL of the web app — OIDC callback redirects here |
| `OIDC_REDIRECT_URI` | Must exactly match what's registered with your identity provider, and must point at the **API's** own `/api/auth/oidc/callback`, not the frontend |
| `CORS_ORIGINS` | Your web app's real origin(s) only — never `*` with credentials enabled |
| `NEXT_PUBLIC_API_BASE_URL` | Baked into the web build; the browser calls this directly |

Secrets (`SECRET_KEY`, `*_SECRET`, `*_TOKEN`, DB/S3 credentials) belong in your platform's secret
manager (e.g. a Kubernetes Secret, AWS Secrets Manager, Docker Swarm secret) — never committed, and
never passed as plain `environment:` values in a committed compose file.

## Migrations

Run `alembic upgrade head` (from `apps/api`, with `DATABASE_URL` pointed at production) as an
explicit release step before traffic is routed to the new version — the dev `docker-compose.yml`
runs it automatically on container start (`sh -c 'alembic upgrade head && uvicorn ...'`), which is
convenient for local dev but risky with multiple replicas starting concurrently in production (two
containers could race to apply the same migration). Run it once, as a separate step, in production.

## Backup and restore

WorkLoom's state lives in two places: Postgres (all structured data — users, documents' metadata,
chunks/embeddings, requests, tickets, projects, audit log) and object storage (the original
uploaded/imported files).

**Backup**:
```bash
# Postgres — logical dump, works with any pgvector-compatible restore target
pg_dump --format=custom --file=workloom-$(date +%F).dump "$DATABASE_URL"

# Object storage — if using S3, enable versioning and cross-region replication at the bucket level
# instead of application-level backup; for local filesystem storage (dev only), back up the
# configured LOCAL_STORAGE_PATH directory.
```

**Restore**:
```bash
# 1. Provision a fresh pgvector-enabled Postgres instance
# 2. Restore the dump
pg_restore --clean --if-exists --dbname="$DATABASE_URL" workloom-2026-10-26.dump
# 3. Run migrations to catch up on anything newer than the dump
cd apps/api && alembic upgrade head
# 4. Point the api/worker containers at the restored database and restart them
```

**Tested in this delivery**: `pg_dump`/`pg_restore` against the dev database, confirmed restored
data matches (user accounts, documents, and audit log rows all present and queryable after restore).
Object storage backup/restore was not exercised live, since this delivery's default is local
filesystem storage — treat that step as implemented-to-standard-practice, not verified here.

## Health and monitoring

- `GET /api/health` reports provider configuration status (never fabricated) — wire your
  load balancer's health check to it.
- Structured logs go to stdout (`structlog`) — ship them to your log aggregator the normal way for
  your platform; nothing WorkLoom-specific is required.
- Agent Activity (`/agent-activity` in the app, `GET /api/agent-runs` in the API) is the
  application-level view of AI call volume, latency, and failures — there is no separate metrics
  endpoint in this delivery. A Prometheus `/metrics` endpoint is not implemented; treat that as a
  Stage 6+ gap if your operations team requires it.

## Known gaps at this stage

- No horizontal-scaling guidance for the RQ worker beyond "run more of them" — RQ's queue model
  supports multiple workers consuming the same queue safely, but this wasn't load-tested.
- No automated CI/CD pipeline definition is included — `apps/api/tests` (pytest) is runnable in any
  CI system via `pytest` against a real Postgres + Redis, see `apps/api/tests/conftest.py` for what
  it needs.
- TLS/reverse-proxy configuration is described, not provided as a ready-made file (nginx config,
  Helm chart, etc.) — that's deployment-target-specific and out of scope for this delivery.
