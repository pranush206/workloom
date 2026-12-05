# WorkLoom

A company knowledge and operations platform: grounded Q&A over company documents, employee
support, onboarding, internal requests, and project coordination — built with real backend logic,
a real Postgres database, and no simulated data.

This README is honest about what stage the build is in. **Treat any claim of "done" outside the
"Implemented and verified" list below as not yet true.**

## Status (updated after each delivery stage)

This is Stage 6 (final) of a 6-stage delivery plan (see [docs/adr/](docs/adr/) and "Delivery stages"
below).

### Implemented and verified — Stage 6 (security, tests, deployment)

- **Rate limiting**: Redis-backed (not in-process, so it holds across multiple API replicas) on
  login, setup, OIDC login, document upload/URL-import, and `/api/ask` — e.g. 10 login attempts/min
  per IP. See `apps/api/app/core/rate_limit.py`.
- **Security headers** on every response: `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, plus HSTS when `APP_ENV=production`.
- **A real automated test suite** (`apps/api/tests`, pytest + httpx, against a real Postgres —
  not SQLite, since the schema genuinely needs pgvector/JSONB/native enums): 16 tests, currently all
  passing, covering login/logout/session invalidation, duplicate-setup rejection, deterministic
  approval routing, self-approval blocking, rejection-blocks-fulfillment, idempotent request
  creation, and document-visibility isolation (private/department/org/admin-sees-all/delete-revokes-
  access). Run with `pytest` from `apps/api` against a real Postgres (see `tests/conftest.py` for
  what it provisions) — **run it inside the same Linux environment WorkLoom actually deploys to**
  (the `api` container, or equivalent); a Windows-local Python venv was observed to hit a
  Redis/rq pipeline encoding fault unrelated to WorkLoom's own code, which the Linux container does
  not reproduce.
- Does **not** cover: retrieval/generation correctness (verified live against Ollama throughout
  Stages 2–5 instead — see each stage's notes; mocking the LLM would test the mock, not grounding),
  and the frontend (no Playwright/component tests — every UI flow in this README was verified by
  driving the real browser by hand instead).
- **Backup/restore verified live**: `pg_dump`/`pg_restore` round-tripped the real dev database
  (users, documents, 64 real audit-log rows) and all data matched after restore. See
  [`docs/deployment.md`](docs/deployment.md).
- **Deployment guide** ([`docs/deployment.md`](docs/deployment.md)): production topology, required
  env vars, migration-as-a-release-step guidance (vs. dev's auto-migrate-on-start), backup/restore
  procedure, and an honest list of what's not covered (no CI pipeline file, no load testing, no
  ready-made reverse-proxy config).
- **Evaluation approach**: no separate synthetic eval harness script was built this stage — instead,
  every stage's README section documents the specific, real inputs/outputs checked live (e.g. Stage
  2's adversarial private-document test, Stage 4's project-summary accuracy check against known
  overdue/blocked tasks). That's the evaluation record for this delivery; see "Known limitations"
  for what a more formal harness would still need to add (a held-out labelled test set, retrieval
  precision/recall numbers, repeatable CI-driven grounding checks).

### Implemented — Stage 5 (external integrations)

- **OIDC single sign-on**: a real, standards-based Authorization Code + PKCE flow
  (`GET /api/auth/oidc/login` → IdP → `GET /api/auth/oidc/callback`) using the IdP's own discovery
  document and JWKS — not vendored to one provider. On first login it provisions a new Employee
  account by email (or links an existing local account), the same way any SSO-first product does.
  **Honesty note**: implemented to spec and code-reviewed, but **not exercised against a live
  identity provider** in this delivery — none was available to configure. Local email/password
  login is unaffected and still works regardless. Treat this the same as the OpenAI/Gemini adapters:
  implemented-to-spec, not verified-against-a-live-service.
- **Document-source integration — Import from URL**: fetches a public web page and ingests it
  through the exact same parse → chunk → embed pipeline as a file upload (Knowledge page → "Import
  a web page instead"). This one *is* verified live — see below.
- **Project/support-system integration — GitHub Issues import**: imports a public GitHub repo's
  open issues as project tasks (Project page → "Import issues from GitHub"), each task linking back
  to its GitHub issue. Idempotent: re-running only imports issues not already imported, tracked via
  a real unique constraint, not an in-memory check. Works against any public repo with zero
  configuration (GitHub's unauthenticated rate limit); `GITHUB_TOKEN` raises that limit or allows
  private repos. This is also verified live — see below.

### Implemented and verified — Stage 4 (agent orchestration and activity tracking)

- **Projects & tasks**: real CRUD, task status (todo/in progress/blocked/done), due dates, blocker
  notes, overdue computed from the actual date — not stored or estimated.
- **A real coordinator**: `/api/ask` now routes between two agents — see
  [`docs/adr/002-agent-coordinator.md`](docs/adr/002-agent-coordinator.md) for why that routing is
  deterministic keyword/name matching, not another model call.
- **Project Agent**: answers project-status questions grounded in real `projects`/`project_tasks`
  rows, cited the same way document passages are. Verified live: asked "What is the status of the
  Acme Website Redesign project? Any blockers or overdue tasks?" against a project with one overdue
  task and one blocked task (with a real blocker note) — the model's answer correctly named both,
  with the right due date and the right blocker reason, each citing the real task row. It proposes
  follow-up tasks as `proposed: true` rows a human must explicitly confirm before they count as real
  (visible in the project page as "Needs your review") — never auto-created.
- **Agent Activity page**: every `/api/ask` call and every Document Quality scan creates a real
  `AgentRun` row — agent selected, human-readable tool-call log, actual token counts from the model
  provider's own response, real duration, outcome. Cost is explicitly shown as "not available for
  local models" rather than invented. Verified by reading the row back after a live run and checking
  it against what actually happened (tokens, duration, tool calls all matched).
- **Document Quality Agent**: scans for documents past their `review_date`, opens a `ReviewIssue`
  routed to the document owner, and sends a real notification — verified by setting a document's
  review date in the past, running the scan, confirming exactly one issue was created and routed to
  the right owner, then running the scan again and confirming it did **not** create a duplicate for
  the same open issue.
- **People directory**: self-reported skills (never inferred), verified project ownership computed
  from real `Project.owner_id`/assignment rows, and an expert search where every match shows the
  exact skill string that matched — no AI judgment of who's "good" at something.
- New document capability this stage needed: documents had no way to edit `review_date` after
  upload, so `PATCH /api/documents/{id}` was added (title/tags/review date) — without it, the
  Document Quality Agent would have had nothing to find.

### Implemented and verified — Stage 3 (tickets, requests, approvals, onboarding)

- **Equipment & access requests**: submit → deterministic approver routing (the requester's
  department manager, or any administrator if the department has no manager or the manager *is* the
  requester) → approve/reject → "Approved, awaiting fulfillment" → fulfill. No step is AI-driven —
  `apps/api/app/services/workflow.py` is plain backend logic, matching the product requirement that
  approval can't be bypassed or self-granted.
- **Verified adversarially, not just read**: the requester got a real `403` trying to approve their
  own request; a non-approver, non-admin employee got `403` trying to approve someone else's; a
  rejected request could not be fulfilled (`403`, since only an `approved` request is fulfillable).
  All three checked over HTTP, then the approve/reject/fulfill flow was repeated through the actual
  browser UI end to end (submit → "Needs your approval" → Approve → "Ready to fulfill" → Mark
  fulfilled) — see the screenshots-equivalent page-text captures from this session if you want the
  raw trace.
- **Duplicate-request prevention**: every request/ticket create call takes a client-generated
  `idempotency_key`; resubmitting the same key returns the original record instead of creating a
  second one (`UniqueConstraint` in Postgres, not just an application-level check) — verified by
  resubmitting the identical payload twice and confirming one row.
- **IT tickets**: `Get guidance` reuses the same grounded retrieval from Stage 2 (points at whatever
  is indexed — troubleshooting docs get retrieved the same way policy docs do, there's no separate
  "IT" retrieval path to maintain), then offers to create a ticket that carries the originating
  conversation as evidence. Support staff (administrators, for now — see "Known limitations") update
  status and assignment; the requester gets a real in-app notification on every comment or status
  change.
- **Onboarding**: admin builds a template with real tasks, assigns it to an employee, the employee
  checks tasks off (server-enforced — only the assignee or an admin can toggle a task), and progress
  is `completed / total` computed from the database, not a stored or estimated number. A department
  manager sees their team's assignments; nobody else does.
- **In-app notifications**: a real bell with an unread badge, polling every 30s, backed by a
  `notifications` table — approvals, rejections, fulfillment, ticket comments/status changes, and
  onboarding assignment all generate one. Clicking a notification marks it read and navigates to the
  relevant record.
- **New admin capability this stage needed**: there was no way to designate a department's manager
  before now (Stage 1 only assigned plain membership). Added
  `PATCH /api/departments/{id}/members/{user_id}` and a small UI for it in Administration — without
  it, approval routing had nothing to route to.

### Implemented and verified — Stage 2 (document ingestion and grounded answers)

- **Document upload**: PDF, DOCX, TXT, Markdown, CSV, up to 25 MB (enforced, not just documented).
  Visibility is org-wide, one department, or private to the uploader; tags and an optional review
  date are stored on the document.
- **Real asynchronous ingestion**: upload → Redis/RQ job → parse → layout-aware chunk → embed → store,
  with the document's status genuinely moving uploaded → queued → processing → indexed/failed in the
  UI as the worker processes it (no fake progress percentage — Ollama doesn't report one, so none is
  shown).
- **Durable job queue**: a separate `worker` container (RQ) survives independently of the API process.
  Verified the hard way, not just in theory — this sandbox's Docker VM is memory-constrained and
  genuinely OOM-killed a worker mid-job during testing; the job came back in `FailedJobRegistry` with
  the document stuck "queued" in Postgres. That exposed two real bugs, now fixed:
  1. The worker command was missing `--with-scheduler`, so RQ's `Retry(...)` backoff never actually
     re-queued a failed job (it only *looks* scheduled; nothing was polling to fire it).
  2. A worker killed mid-job (not just a function that raised an exception) left the DB row stuck in
     `processing` forever. `apps/api/app/jobs/reconcile.py` now runs once at worker startup and
     requeues any job still marked `processing` (which, by construction, can only mean a previous
     worker was killed while running it) — exercised live when the reconciler picked the orphaned
     job back up and it completed successfully on retry.
- **Retry and cancellation**: a failed version can be retried from the UI; a queued/processing version
  can be cancelled. Both covered by server-side permission checks (owner, knowledge editor, or admin).
- **Grounded Ask WorkLoom assistant**: retrieval → generation → citation, streamed token-by-token over
  SSE, backed by a real local model (Ollama `llama3.2:3b` + `nomic-embed-text`, both running in
  `docker-compose`). Verified end-to-end with real documents, not fixtures:
  - A question answerable from an indexed document gets a correct, cited answer (checked the model's
    answer against the source text by hand).
  - **Authorization is enforced before retrieval, not after**: uploaded a *private* document as the
    admin, then asked the same question as a non-owner employee — zero chunks from that document were
    retrieved and nothing in its content leaked into the answer. Asked again as the owner — retrieval
    correctly found it and cited it, with the right excerpt. This is the one property the whole design
    exists to guarantee (see `app/core/document_access.py` and `app/services/retrieval.py`), and it
    held under an actual adversarial-ish test, not just by inspection.
  - A citation chip in the UI opens a modal showing the exact source excerpt, document title, and
    version — "opens the correct source passage" was checked, not assumed.
  - A question with no genuinely relevant evidence gets an honest answer ("not stated in the provided
    passages") rather than a fabricated one; evidence is described in words ("Supported by N passages
    from M documents"), never as a fake confidence percentage.
- **AI provider adapters**: Ollama (default, real, running), OpenAI and Gemini (real implementations,
  calling their actual current chat/embedding endpoints — not stubs — but unconfigured until you set
  `OPENAI_API_KEY` / `GEMINI_API_KEY`; switching providers needs no schema change because every
  provider is asked for 768-dimension embeddings).
- **Storage**: local filesystem by default (`apps/api/data/documents`, gitignored); S3-compatible
  backend implemented and selected automatically once `S3_*` env vars are set (see "Known
  substitutions" for why MinIO isn't running by default here).

### Implemented and verified — Stage 1 (carried forward)

- Organization setup wizard (admin sets the real company name on first run — nothing is hardcoded).
- Local email/password authentication: bcrypt-hashed passwords, short-lived JWT access tokens in an
  httpOnly cookie, rotating refresh tokens persisted in Postgres (revocable, 14-day expiry).
- Role-based access control enforced **server-side** on every route (`app/core/permissions.py`):
  Administrator, Manager (department-scoped), Employee, Knowledge Editor, Auditor. The frontend
  hides nav items by role as a convenience only — it is not the access control.
- Departments and department memberships (many-to-many; a user can manage a department without
  being an admin).
- User management: admin can invite users, assign roles and departments, deactivate/reactivate
  accounts.
- Append-only audit log (`audit_events` table) recording auth attempts (success/denied),
  department/user creation and updates — actor, action, object, outcome, timestamp. No
  update/delete path is exposed to application users.
- Postgres schema managed by Alembic migrations (`apps/api/migrations`), verified to survive a
  container restart.
- Next.js application shell: collapsible sidebar, top bar with search/notifications placeholder and
  profile menu, light/dark theme (system-detected, user-overridable, persisted locally), full
  keyboard focus states, responsive layout. Navigation adapts to the signed-in user's roles
  (e.g. "Administration" is not rendered for non-admins, and the route itself 403s server-side if
  called directly).
- Overview dashboard: every number shown (user count, active users, department count) comes from a
  real SQL query against the current organization. No invented metrics.

**Verified by hand** (Playwright/pytest harness not yet wired up — see "Known limitations"):
admin setup → login → create department → create employee user → employee login → employee denied
admin-only actions (403, both via direct API call and via the hidden nav route) → logout invalidates
the session → Postgres restart does not lose data.

### Implemented but requires configuration you haven't provided yet

- **OIDC single sign-on**: the config surface exists (`OIDC_ISSUER`, `OIDC_CLIENT_ID`,
  `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI` in `.env`) and `/api/auth/setup-status` reports whether
  it's configured, but the actual OIDC redirect/callback flow is **not built yet** — the login
  page's SSO button is disabled and says so. Local email/password auth works today regardless.
- **OpenAI / Gemini as the active AI provider**: the adapters are real (Stage 2), but `DEFAULT_AI_PROVIDER`
  defaults to `ollama`. Set `OPENAI_API_KEY`/`GEMINI_API_KEY` and `DEFAULT_AI_PROVIDER` to switch —
  untested against live OpenAI/Gemini accounts in this delivery (no keys were available), so treat
  the HTTP call shapes as implemented-to-spec rather than "verified against the real API."
- **S3 object storage**: implemented, selected automatically once `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/
  `S3_SECRET_KEY` are set. Local filesystem storage is what's actually been exercised in this delivery.

### Planned (not built — out of scope for this delivery, not hidden)

Projects/People/Agent Activity, OIDC, and the two Stage 5 integrations are all built (see above).
What's genuinely not built: Google Drive/SharePoint/Confluence-style document connectors, a
Jira/Slack connector, a formal synthetic evaluation harness script, a CI pipeline definition, and
frontend component/E2E tests. None of these are faked anywhere in the app — see each stage's section
above for what exists instead and why.

## Delivery stages (all six complete)

1. **Authentication, database, permissions, application shell** — done (Stage 1).
2. **Document ingestion and grounded answers** (Knowledge, Ask WorkLoom, Knowledge Agent) — done
   (Stage 2). The "Knowledge Agent" from the product spec is, concretely, the retrieval + citation
   pipeline described above.
3. **Tickets, requests, approvals, onboarding** — done (Stage 3). The product spec's "Workflow
   Agent" and "Onboarding Agent" are, concretely, deterministic backend state machines plus (for IT
   Support) the Stage 2 grounded-retrieval capability — not a separate AI decision-maker, because the
   spec itself requires approval logic to be deterministic and non-bypassable.
4. **Agent orchestration and activity tracking** — done (Stage 4). Projects, People, Agent Activity,
   a real coordinator, Project Agent, Document Quality Agent.
5. **External integrations** — done (Stage 5). OIDC (implemented, not verified live — no IdP was
   available), URL document import and GitHub Issues import (both verified live).
6. **Security hardening, tests, deployment docs** — done, this stage. Rate limiting, security
   headers, a real pytest suite, a deployment guide, and a verified backup/restore cycle.

Each stage ships with working, verified behavior before the next one starts — not a UI mockup
followed by a promise.

## Architecture

```
WorkLoom/
├── apps/
│   ├── api/   FastAPI + SQLAlchemy 2.0 (async) + Alembic, Python 3.12
│   └── web/   Next.js 16 (App Router) + React 19 + TypeScript + Tailwind CSS 4
├── docs/
│   └── adr/   Architecture decision records
├── docker-compose.yml
└── .env.example
```

- **Database**: PostgreSQL 16, one schema per deployment (single-tenant per instance — the spec is
  "one company manages its own knowledge").
- **Auth**: local bcrypt + JWT today; OIDC adapter surface exists, flow not implemented (Stage 5).
- **Authorization**: a single `Principal`/`load_principal` path
  (`apps/api/app/core/permissions.py`) is the one source of truth for role and department-scope
  checks. Every route depends on it; there is no route that trusts a client-supplied role.
- **Retrieval**: own RAGFlow-inspired ingestion/retrieval pipeline (chunk → embed → pgvector cosine
  search), not the RAGFlow service itself — see
  [`docs/adr/001-retrieval-pipeline.md`](docs/adr/001-retrieval-pipeline.md) for why, and how that
  preserves RAGFlow attribution. Permission filtering is a SQL predicate inside the same query that
  does the vector search (`app/core/document_access.py`, `app/services/retrieval.py`), not a
  post-filter — see Stage 2's verification notes above.
- **Background jobs**: Redis + RQ, a dedicated `worker` container, `--with-scheduler` for retry
  backoff, and a startup reconciliation pass for jobs orphaned by a worker crash
  (`apps/api/app/jobs/reconcile.py`).
- **AI providers / object storage**: explicit provider interfaces
  (`apps/api/app/services/ai/`, `apps/api/app/services/storage/`) so each can report "Not configured"
  independently rather than silently falling back to something else.

## Local development

Prerequisites: Docker Desktop, Node.js 20+, Python 3.12+ (only needed if you want to run the API
outside Docker for faster iteration). **Ollama + llama3.2:3b + nomic-embed-text need real RAM** — see
"Resource requirements" below before you judge Ask WorkLoom's speed on a tight machine.

```bash
cp .env.example .env
# edit .env: set a real SECRET_KEY (openssl rand -base64 48), adjust POSTGRES_* if needed
docker compose up -d --build        # postgres, redis, api, worker, web, ollama
docker compose up ollama-pull       # one-time: pulls the default models into a volume (~2.3GB)
```

- API: http://localhost:8000 (override with `API_PORT` in `.env` if that port is taken)
- Web: http://localhost:3000 (override with `WEB_PORT`)
- Ollama: http://localhost:11434 (override with `OLLAMA_PORT`)
- First run: open the web URL, you'll land on the setup wizard — that creates your organization and
  the first Administrator account. There is no seeded/default admin account; you create the real one.

### Resource requirements

This stack runs Postgres, Redis, Ollama (serving a 3B-parameter model), the API, a worker, and the
Next.js dev server at once. In the environment this was built and verified in — a Windows machine
with ~16GB RAM shared with the IDE, browser, and everything else — things got genuinely tight: the
host dropped to ~1.5GB free, and the Docker VM was observed to OOM-kill the ingestion worker mid-job
during testing (see Stage 2 notes above for how that's now handled). If you're on a similarly
constrained machine, give Docker Desktop as much memory as you reasonably can, and expect document
ingestion and Ask WorkLoom responses to take longer than the few seconds seen on a machine with
headroom. This is a real operational characteristic of running a local LLM, not a bug to paper over.

### Running the API outside Docker (faster iteration)

```bash
cd apps/api
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
cp .env .env   # or hand-edit apps/api/.env — DATABASE_URL should point at localhost, not `postgres`
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In a second terminal, the ingestion worker (needs Redis and, for the default provider, Ollama running):

```bash
cd apps/api && source .venv/Scripts/activate
python -m app.jobs.reconcile && rq worker --with-scheduler --url redis://localhost:6379/0 ingestion
```

### Running the tests

```bash
docker compose exec -T \
  -e DATABASE_URL=postgresql+asyncpg://workloom:workloom@postgres:5432/workloom_test \
  -e REDIS_URL=redis://redis:6379/1 \
  -e SECRET_KEY=test-secret-key-at-least-32-characters-long \
  api python -m pytest -q
```

Run it inside the `api` container (as above), not a Windows-local venv — see "Known limitations".
The suite creates and drops its own `workloom_test` database each run; it never touches your dev data.

### Running the web app outside Docker

```bash
cd apps/web
npm install
npm run dev
```

## Configuration reference

All configuration is environment variables (see `.env.example`). Anything left blank is reported as
"Not configured" by `GET /api/health` and in the relevant part of the UI — the app never silently
falls back to sample data or a different provider when a credential is missing.

| Variable | Purpose | If unset |
|---|---|---|
| `SECRET_KEY` | JWT signing | **Required** — app refuses to start |
| `DATABASE_URL` | Postgres connection | **Required** |
| `OIDC_ISSUER`/`OIDC_CLIENT_ID`/`OIDC_CLIENT_SECRET` | SSO | SSO button disabled, local auth still works |
| `DEFAULT_AI_PROVIDER` | Which provider serves embeddings + chat | `ollama` |
| `OPENAI_API_KEY` | OpenAI provider | Provider reports not configured if selected without a key |
| `GEMINI_API_KEY` | Gemini provider | Provider reports not configured if selected without a key |
| `OLLAMA_BASE_URL`/`OLLAMA_CHAT_MODEL`/`OLLAMA_EMBEDDING_MODEL` | Local model provider | Default provider; requires the `ollama` service + `ollama-pull` to have run |
| `S3_ENDPOINT_URL`/`S3_ACCESS_KEY`/`S3_SECRET_KEY` | Document storage | Falls back to local filesystem storage (`apps/api/data`) for dev |

## Known substitutions (environment-specific, not a design choice)

- **Object storage**: local filesystem storage is the implemented, verified default (see
  `apps/api/app/services/storage/local.py`). MinIO is the documented production-like option for
  local dev, with real S3 as the actual production path, but no MinIO container runs here — in the
  sandbox this was built in, the official `minio/minio` and `quay.io/minio/minio` registry images
  were not reachable. If you hit the same issue, use any S3-compatible image you trust, or AWS S3
  directly, by setting `S3_ENDPOINT_URL`. The `S3Storage` adapter (`apps/api/app/services/storage/s3.py`)
  is implemented against the standard S3 API but has not been exercised against a live bucket in this
  delivery — treat it as implemented-to-spec, not verified.

## Known limitations

- **A pytest suite exists (16 tests, passing) but is backend-only.** No Playwright/frontend tests —
  every UI flow described in this README was verified by hand in a real browser, not by a repeatable
  test file. Treat the UI as a gap in automated coverage, not unverified.
- **Run the test suite inside a Linux environment** (the `api` container, or any Linux CI runner),
  not a Windows-local Python venv: on this machine, running `pytest` from a native Windows venv hit
  a `redis.exceptions.ResponseError` ("wrong number of arguments for 'hset'") when RQ enqueued a job
  — reproducible outside pytest too, with the exact same redis-py/rq versions. The same code,
  against the same Redis server, from inside the Linux `api` container, enqueues and processes jobs
  correctly (as it did live throughout Stages 2–5) and all tests pass. This looks like a
  Windows-specific redis-py/rq interaction, not a WorkLoom bug — but it wasn't root-caused further,
  so treat it as an open question if you hit it, not a confirmed diagnosis.
- No password reset / "forgot password" flow yet.
- Audit log has no UI yet (Stage 4, alongside Agent Activity) — it's real and queryable in Postgres
  today (now including `document.uploaded`, `document.indexed`, `document.ingestion_failed`,
  `document.retry`, `document.cancelled`, `document.deleted`), just not exposed in the app.
- Single organization per deployment; there is no cross-tenant isolation to verify because there is
  only one tenant per running instance.
- **PDF OCR is not implemented.** A scanned/image-only PDF with no text layer fails ingestion with an
  explicit error rather than silently producing an empty document.
- **No reranking stage.** Retrieval is cosine similarity only; a documented, implemented place for a
  reranker exists in the design (see the ADR) but isn't built.
- A citation similarity threshold (cosine distance ≤ 0.65) decides what counts as "relevant enough to
  retrieve"; with a very small or very homogeneous document set, this can surface a handful of
  weakly-related passages for an off-topic question rather than returning zero. In testing, the
  model's system prompt reliably caught this and said the evidence didn't answer the question — but
  that's a model-honesty behavior on top of a retrieval heuristic, not a hard guarantee the way "zero
  chunks retrieved → fixed insufficient-evidence message, no model call" is for a completely empty
  index.
- The `/api/ask` orphaned-job and retry mechanics were exercised by a **real** worker crash during
  this delivery (see Stage 2 notes), not a synthetic test — which is good evidence they work, but is
  not the same as a reproducible regression test asserting it.
- **"Support staff" for IT tickets is any Administrator** — there's no dedicated IT-support role yet.
  If you want ticket management separated from org administration, that's a Stage 4+ role-model
  change, not something to assume already exists.
- **Notifications are in-app only.** No email/Slack delivery; if a user isn't looking at WorkLoom,
  they won't know a request was approved until they open it.
- **Approver routing resolves one department manager per request**, using the requester's first
  department membership if they belong to more than one. A requester in multiple departments with
  different managers doesn't get to choose which one approves — this is a real simplification, not
  an oversight to paper over.
- Idempotency keys are client-generated UUIDs; the guarantee ("same key → same record") only holds
  if the client actually reuses the key on retry, which the web app does (generated once per form,
  regenerated only after a successful submit) — a different client integration would need to follow
  the same contract.

## License

Project license: TBD by you (not set by this delivery). WorkLoom's retrieval design is inspired by
[RAGFlow](https://github.com/infiniflow/ragflow) (Apache License 2.0) — see
[docs/adr/001-retrieval-pipeline.md](docs/adr/001-retrieval-pipeline.md) for what was and wasn't
reused, and preserve RAGFlow's license notice if you later vendor any of its code directly.
