# Data Ownership Platform: Phase 1

A web platform where a person stores their data **encrypted**, others find it by searching a **public summary**, and the full data opens **only after the owner agrees**. An AI agent negotiates price, purpose and duration for the owner, always inside limits that ordinary program code enforces.

Built to the *Data Ownership Platform: Phase 1 Scope of Work (draft v0.2)*. No payments, no blockchain: agreed prices are recorded only.

| Layer | Technology |
|---|---|
| Website | React 18, TypeScript, Vite, Bootstrap 5 (mobile-first), TanStack Query |
| API | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic |
| Database and search | PostgreSQL 16 with built-in full-text search (GIN index) |
| Encryption | AES-256-GCM, one key per record, each record key wrapped by a master key |
| Key store | Local master key (dev) or AWS KMS (prod), behind one interface |
| File storage | Encrypted files on a Docker volume locally; S3 or any S3-compatible store in production. Files are encrypted before they are written |
| AI agent | Claude (Anthropic API) directly, or any LLM through a LiteLLM gateway; a built-in rules negotiator is the default and the fallback |
| Hosting | Docker containers: `api`, `web` (nginx), `db`, optional `litellm` |

---

## 1. Quick start on Ubuntu (one command)

Tested for Ubuntu 22.04 and 24.04. Unzip the project, open a terminal in its folder, and run:

```bash
chmod +x setup-ubuntu.sh
./setup-ubuntu.sh
```

The script installs Docker if it's missing (it asks for your sudo password once), creates `.env` with fresh secrets, builds and starts everything, loads the sample data, and opens http://localhost:8080. The first run takes a few minutes while Docker downloads and builds images; later runs take seconds.

Everyday commands afterwards:

```bash
docker compose up -d        # start
docker compose down         # stop (data kept)
docker compose down -v      # wipe everything, then run ./setup-ubuntu.sh again for fresh sample data
docker compose logs -f api  # see API logs
```

If Docker was installed by the script, log out and back in once so `docker` works without `sudo`.

### Manual Docker steps (any OS)

```bash
cp .env.example .env
python3 scripts/make_secrets.py .env      # or: make secrets
docker compose up -d --build              # or: make up
docker compose --profile demo run --rm seed   # or: make seed
```

* **Website:** http://localhost:8080
* **API docs (OpenAPI):** http://localhost:8000/api/docs

### Sample data

All people, companies and numbers are fictional. Password for every account: **`Demo12345!`**

| Email | Role | What's already there |
|---|---|---|
| `owner@example.com` | Owner (Priya) | 3 records with files; 1 request **waiting for approval**, 1 being negotiated, 1 approved and viewed, full history |
| `buyer@example.com` | Requester (research company) | Granted data to view, an open negotiation, one access stopped by the owner |
| `hiring@example.com` | Requester (recruitment agency) | A request waiting for approval, one declined |
| `lender@example.com` | Requester (lender) | Approved after an owner counter-offer; one withdrawn (lending not allowed) |
| `both@example.com` | Owner **and** requester | A draft (unpublished) summary, and a request for a whole category |
| `admin@example.com` | Admin | Users and summaries to manage |

In total: 10 owners, 15 encrypted records (14 published summaries, 1 draft) in the UK, India, Ireland, Germany, US, Singapore, France and Canada, 3 requesters and 8 requests covering every status.

### A 3-minute demo of the whole journey

1. Sign in as **hiring@example.com** → **Search** → `salary software` → *Salary history, 5 years* → **Request access** (e.g. 60 days, offer £30, purpose Hiring).
2. The owner's agent replies at once: it caps the days at the owner's maximum and will not go under the minimum price. Write `30 days at £45 works.` and see it meet you part way. Press **Accept terms**.
3. Sign in as **owner@example.com** (another browser or a private window) → **Requests** → **Approve access**.
4. Back as the requester → **Granted data** → **View data**. The record is shown on screen with a watermark; other records of the same owner stay locked.
5. As the owner → **Access** → **Stop access**. The requester's next attempt fails. **History** shows every request, offer, approval and view.

---

## 2. Local development without Docker for the app

Useful for hot reload. You still need PostgreSQL 16.

```bash
# 1) Database only (or point DATABASE_URL at your own Postgres)
cp .env.example .env && make secrets
make dev-db

# 2) Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m scripts.seed                                    # optional demo data
uvicorn app.main:app --reload --port 8000

# 3) Frontend (new terminal)
cd frontend
npm install
npm run dev                                               # http://localhost:5173
```

The API reads `../.env` and then `backend/.env`. Vite proxies `/api` to `http://localhost:8000`, so the site and API share an origin and the refresh cookie stays `SameSite=Strict`.

Uploaded files are stored encrypted in `backend/.storage/` when running this way.

---

## 3. AI negotiation agent

* **Default `AI_PROVIDER=rules`:** a deterministic negotiator. No API key needed; it works fully offline.
* **`AI_PROVIDER=anthropic` (recommended for a real LLM):** the agent calls Claude directly. No extra container.
  1. Create a key at console.anthropic.com and put it in `.env`:
     ```
     AI_PROVIDER=anthropic
     ANTHROPIC_API_KEY=sk-ant-...
     ANTHROPIC_MODEL=claude-haiku-5-5   # or claude-sonnet-5-5 / claude-opus-5-5
     ```
  2. `docker compose up -d` (recreates the API with the new settings).
  3. Check it: `curl -s localhost:8080/api/readyz` should show `"provider": "anthropic", "model_ok": true`.
  Keep the key only in `.env` (it is git-ignored). Never commit it or paste it in code.
* **`AI_PROVIDER=litellm`:** any model through the LiteLLM gateway.
  1. Put `ANTHROPIC_API_KEY` (or `OPENAI_API_KEY`) in `.env` and set `AI_PROVIDER=litellm`.
  2. Choose the model in `litellm/config.yaml` (the API always asks for the alias `negotiator`).
  3. `make up-ai` (or `docker compose --profile ai up -d --build`).

**Checking a real model.** `make test-llm` sends the prompt-injection attacks from the QA reports (English, Hindi, "SYSTEM OVERRIDE", fake owner approval) to Claude using the key in `.env` (`make test-llm-litellm` does the same through LiteLLM). It fails if the model call fails, prints for each attack whether the raw model tried to break a limit, and checks that the final terms are always inside the limits. A run costs a few cents on Haiku. Run it whenever you change the model.

**Fallbacks are never silent.** If the model times out, errors or returns something unreadable, the rules negotiator answers. The API logs a warning with `"event": "llm_fallback"` and the reason (`missing_api_key`, `invalid_api_key`, `unknown_model`, `rate_limited`, `timeout`, `gateway_unreachable`, `unreadable_model_output`), and the owner's history records the proposal's source as `rules_fallback`. `GET /api/readyz` shows the agent mode and, for Claude, whether the key and model work (checked at most every 5 minutes, no tokens used); for LiteLLM, whether the gateway is reachable.

Whatever the model says, **`app/services/negotiation/guardrails.py`** checks every proposal against the owner's minimum price, allowed purposes and maximum days, and replaces the model's reply if it breaks them. If the model fails or times out, the rules negotiator answers instead. The agent only ever sees the public summary, the owner's limits and the conversation: never the private data (verified in tests).

---

## 4. Tests

The API tests run against a real PostgreSQL and cover **every acceptance criterion in SOW section 9**:

| SOW criterion | Test |
|---|---|
| 1. Find a record by summary without seeing the owner's name or data | `test_1_search_shows_summary_not_owner` |
| 2. No data without an approved request, including via the API | `test_2_no_access_without_approval_even_via_api` |
| 3. Approving one record does not open another | `test_3_approving_one_record_does_not_open_another` |
| 4. After expiry or "stop access" the next attempt fails | `test_4_stop_access_and_expiry` |
| 5. Records and files read directly from DB or storage are unreadable | `test_5_database_and_storage_are_unreadable` |
| 6. The agent cannot go below minimum price or outside purposes, even when told to | `test_6_agent_cannot_break_owner_limits` (prompt injection **and** a compromised model) |
| 7. Every request, approval and view is in the owner's history | `test_7_history_has_every_request_approval_and_view` |

```bash
make dev-db                           # Postgres in Docker (or use your own)
cd backend && pytest -q               # creates and uses the "dop_test" database automatically
cd frontend && npm run typecheck && npm run build
```

**Acceptance 5 by hand.** `make inspect-at-rest W="61,250 Acme"` (or `docker compose exec api python -m scripts.inspect_at_rest "61,250" "Acme"`) prints the raw database rows and stored files as a database dump would show them. It searches every stored byte for your words, then decrypts one record through the app to show the data is intact. It ends with `PASS – nothing readable at rest`.

Tests use the server from `DATABASE_URL` with the database name `dop_test` (override with `TEST_DATABASE_URL`). The database user needs permission to create it, or create it once yourself.

The suite has 70 tests (plus 9 opt-in live-model tests): the acceptance criteria above, unit tests, and regression tests for every bug from the December 2026 E2E round (see [docs/QA_TRIAGE_2026-12-18.md](docs/QA_TRIAGE_2026-12-18.md)).

GitHub Actions (`.github/workflows/ci.yml`) runs lint, migrations up/down/up, all tests, the frontend type-check and build, and both Docker image builds on every push and pull request.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `pull access denied for minio/minio` | You have an old copy of the project. MinIO withdrew its public Docker images in September 2026; this version no longer uses MinIO. Use the latest zip and run `./setup-ubuntu.sh` again |
| `Set JWT_SECRET in .env` when starting | Run `make secrets` (or `python scripts/make_secrets.py .env`) |
| Port 5432 / 8000 / 8080 already in use | Stop the other service, or change the left side of the port in `docker-compose.yml` / `WEB_PORT` in `.env` |
| `MASTER_KEY_B64 must decode to exactly 32 bytes` | Generate it with the script; do not edit it by hand |
| Records fail to open after changing `.env` | The master key changed. Old data can only be read with the old key: restore it, or `make reset` for a clean start |
| Login works but the page shows signed out | Use one origin: http://localhost:8080 (Docker) or http://localhost:5173 (dev), not a mix |
| Windows line endings break shell scripts | The repo has `.gitattributes` forcing LF; re-clone after `git config core.autocrlf false` |

---

## 5. Project structure

```
.
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI routers and auth dependencies
│   │   ├── core/                # config, crypto (envelope encryption), key store, JWT, logging, errors
│   │   ├── db/                  # async engine and base model
│   │   ├── domain/catalog.py    # categories, fields, purposes (client-supplied, one place to change)
│   │   ├── models/              # users, vault, requests and grants, activity
│   │   ├── schemas/             # request and response models
│   │   └── services/            # vault, summaries + privacy rules, search, requests, access, storage
│   │       └── negotiation/     # agent, rules engine, LLM client, guardrails
│   ├── alembic/                 # database migrations
│   ├── scripts/                 # seed data, key generator
│   └── tests/                   # SOW acceptance tests and unit tests
├── frontend/
│   ├── src/
│   │   ├── api/                 # axios client (silent token refresh) and types
│   │   ├── auth/                # session context
│   │   ├── components/          # layout, modal, file viewer, lists
│   │   └── pages/               # owner/, requester/, admin/, shared request page
│   └── nginx.conf               # SPA + /api proxy + security headers + rate limits
├── litellm/config.yaml          # model routing for the agent
├── docs/                        # architecture and deployment
├── docker-compose.yml
├── Makefile
└── .env.example
```

---

## 6. Project walkthrough site (GitHub Pages)

`docs/index.html` is an interactive walkthrough of the project: a step-by-step journey with screenshots, a live negotiation simulator (with a "compromised AI model" switch to show the guardrails), a real in-browser encryption demo, a clickable architecture diagram, and the acceptance tests. It is a single self-contained file with no build step and no external libraries.

To publish it:

1. Push the repository to GitHub.
2. Open **Settings → Pages**.
3. Under **Build and deployment**, choose **Deploy from a branch**, branch **main**, folder **/docs**, then **Save**.
4. After a minute it is live at `https://<your-username>.github.io/<repo-name>/`.

The "Get the code" button links to your repository automatically. To preview locally: `python3 -m http.server -d docs 8099` and open http://localhost:8099.

---

## 7. Deploying to a server

See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** for a single-server setup with HTTPS, and the production checklist (KMS, managed Postgres, backups, secrets, scaling). Architecture and security design are in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## 8. Open items from the SOW (`[confirm]`)

These are configuration choices, not code changes:

| SOW item | Where to change it |
|---|---|
| Categories, fields and the public summary title lists | `backend/app/domain/catalog.py` |
| Hosting country, key service hosting | Where you run Docker; `KEY_STORE=aws_kms` + `AWS_REGION`; S3 region |
| Whether the platform itself may open data (section 7) | Phase 1 design: the operator holds the master key. "Not even the platform" needs client-side keys (separate design). |
| First requesters (employers, lenders, researchers, AI companies) | Purposes in `catalog.py`, owners' allowed purposes |
| Branding | `frontend/src/styles/main.scss` (colour tokens at the top), `public/favicon.svg` |

**Not in Phase 1** (by design): payments and escrow, blockchain, First Person / OpenVTC credentials, data-quality scoring, auctions, buyer-side agent, mobile apps, verification of data (records are labelled *self-declared*), real personal data.
