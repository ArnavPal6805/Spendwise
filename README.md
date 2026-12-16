# SpendWise

**Understand where your money goes.** SpendWise is a full-stack personal finance app: import bank statements (CSV or PDF) and get automatic categorisation, budgets, savings goals, subscription detection, anomaly alerts, multi-month trends, and optional AI insights powered by Google Gemini (free tier).

**Live demo:** [spendwise-oluz.onrender.com](https://spendwise-oluz.onrender.com) (click *Explore the demo account*; the free server may take up to a minute to wake up) · **Deploy your own for free:** [DEPLOY.md](DEPLOY.md)

> SpendWise analyses statements you choose to import. It never asks for bank passwords and does not give financial advice.

## Highlights

| Area | What it does |
| --- | --- |
| **Smart import** | Upload any bank CSV or **PDF statement** (tables are extracted page by page with pdfplumber; password-protected PDFs are supported). Columns are auto-detected (date, narration, amount or debit/credit, account), with a preview step to fix the mapping. Handles `₹1,234.50`, `(250)`, `500 Cr/Dr`, day-first dates. Exact duplicates are skipped by fingerprint; every import can be **undone**. |
| **Rules engine** | Each user owns editable categories (colour, icon, type) and auto-categorisation rules (`contains` / `starts with` / regex, with priorities). Recategorise a transaction and tick *“always categorise like this”* to create a rule that is applied retroactively. Manual and AI choices are never overwritten. |
| **AI (optional)** | *Categorise with AI* sends uncategorised merchants to Gemini with a JSON schema restricted to the user's own categories, and creates rules from the answers. *Ask SpendWise* answers questions like “Which subscriptions could I cut?” using an aggregated summary only, so raw transaction descriptions stay on the server. |
| **Analytics** | Monthly income / spend / net / savings rate, month-end **forecast** from the daily run-rate, daily and cumulative spend, category breakdown, top merchants, 3–12 month trends. |
| **Anomaly detection** | Flags expenses whose z-score against that category's 12-month history is above 3. |
| **Subscriptions** | Detects recurring charges for *any* merchant from cadence regularity (weekly, monthly, quarterly, annual) and amount stability, with no hardcoded brand list. Predicts the next charge and marks lapsed ones inactive. |
| **Budgets & goals** | Per-category monthly budgets (copy from last month, “safe to spend per day”), savings goals with contributions and a required monthly amount. |
| **Notifications** | Budget at 80% or 100%, upcoming renewals, unusual charges, goal deadlines and uncategorised transactions. |
| **Secure sessions** | Short-lived JWT access token kept only in memory, plus a rotating refresh token in an `httpOnly`, `SameSite=strict` cookie (stored hashed). Reusing an old refresh token revokes the whole session family; logout and password changes revoke sessions server-side. |
| **Multi-user** | bcrypt-hashed passwords. Every query is scoped to the signed-in user, and tests cover cross-tenant access. Per-user currency and number format, dark/light theme, CSV export, account deletion. |

## Architecture

```mermaid
flowchart LR
  B[Browser<br/>React SPA] -->|/ and /api| N[nginx]
  N -->|static files| S[(dist/)]
  N -->|/api| A[FastAPI<br/>uvicorn x2]
  A --> P[(PostgreSQL 16)]
  A --> R[(Redis 7<br/>cache + rate limit)]
  A -. optional .-> C[Gemini API]
```

```
backend/
  app/
    core/        config (pydantic-settings), JWT + refresh tokens + bcrypt, Redis cache & rate limiter
    api/routes/  auth, transactions, imports, categories & rules, budgets/goals/subscriptions, analytics & AI
    services/    importer, PDF statements, categorizer (rule engine), recurring detection, duplicates,
                 analytics, sessions (refresh-token rotation), ai
    models.py    SQLAlchemy 2.0 ORM: users, accounts, categories, rules, transactions, budgets, goals…
    seed.py      deterministic demo account (7 months of data)
  alembic/       versioned schema migrations
  tests/         pytest: parsing, PDF import, rules, recurring detection, API flows, sessions,
                 tenant isolation, AI (mocked)
frontend/
  src/
    pages/       Dashboard, Transactions, Insights, Budgets, Goals, Subscriptions, Categories, Imports, Settings
    components/  layout, import wizard, transaction editor, toasts, safe Markdown renderer
    lib/         typed API client, TanStack Query hooks, formatters
  e2e/           Playwright browser tests (desktop + mobile)
  nginx.conf     SPA + reverse proxy (single origin, no CORS in production)
render.yaml      free deployment blueprint (Render + Neon), see DEPLOY.md
```

## Tech stack

- **Frontend:** React 18, TypeScript, Vite, React Router 7, TanStack Query 5, Recharts, Lucide, Vitest + Testing Library, Playwright
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, pandas, pdfplumber, PyJWT, bcrypt, Google Gen AI SDK (Gemini)
- **Data:** PostgreSQL 16, Redis 7
- **DevOps:** Docker multi-stage builds, nginx, Docker Compose, GitHub Actions (lint, tests, migration check, image build, end-to-end browser tests), Ruff; deployed on Render + Neon

## Quick start (Docker)

```bash
git clone https://github.com/ArnavPal6805/Spendwise.git
cd Spendwise
cp .env.example .env        # set SECRET_KEY; optionally GEMINI_API_KEY
docker compose up --build   # or: make up
```

| Service | Address |
| --- | --- |
| App | http://localhost:8080 |
| API docs (Swagger) | http://localhost:8000/api/docs |
| Health check | http://localhost:8000/api/health |

Sign in with **Explore the demo account** (`demo@spendwise.app` / `demo12345`) to see seven months of realistic data, or create your own account and import `sample_transactions_*.csv`.

`docker compose down` stops the stack and keeps data; `docker compose down -v` deletes it.

## Deploy for free

`render.yaml` deploys the frontend (Render static site) and the backend (Render free Docker web service), with the database on Neon's free Postgres. Step-by-step guide: **[DEPLOY.md](DEPLOY.md)**.

## Local development

Requirements: Python 3.12+, Node 22+, PostgreSQL (Redis is optional: without it caching is off and rate limiting is in-process).

```bash
# API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env               # point DATABASE_URL at your PostgreSQL
alembic upgrade head
python -m app.seed                 # optional demo account
uvicorn app.main:app --reload --port 8000

# Web (new terminal), proxies /api to :8000
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

### Tests and checks

```bash
cd backend && pytest && ruff check .            # 55 tests
cd frontend && npm run typecheck && npm test    # 8 unit tests

# End-to-end: real browser against the running Docker stack (docker compose up first)
cd frontend && npx playwright install chromium  # first time only
npm run e2e                                     # 11 tests, desktop + mobile
npm run e2e:ui                                  # interactive mode, watch the browser click through
```

After changing models: `alembic revision --autogenerate -m "describe change"` (or `make migrate m="..."`).

## Configuration

All configuration is environment-driven (see `.env.example` and `backend/.env.example`).

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL (PostgreSQL in production, SQLite works for tests) |
| `REDIS_URL` | Enables analytics caching and shared rate limiting |
| `SECRET_KEY` | JWT signing key; startup fails in `production` if left at the default |
| `CORS_ORIGINS` | Comma-separated origins (only needed when the SPA is served from another origin) |
| `GEMINI_API_KEY`, `AI_MODEL` | Enable AI features with a free [Google AI Studio](https://aistudio.google.com/apikey) key (default model `gemini-3.5-flash-lite`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `COOKIE_SECURE`, `COOKIE_SAMESITE` | Session lifetime and refresh-cookie flags (Secure is automatic in `production`) |
| `MAX_UPLOAD_MB`, `LOGIN_RATE_LIMIT_PER_MINUTE`, `WEB_CONCURRENCY` | Limits and worker count |
| `SEED_DEMO`, `DEMO_EMAIL`, `DEMO_PASSWORD` | Demo account: `true` creates it once, `reset` rebuilds it on every start |

## API overview

Full interactive schema at `/api/docs`. All routes except auth and health need `Authorization: Bearer <access token>`.

| Area | Endpoints |
| --- | --- |
| Auth & profile | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET/PATCH/DELETE /me`, `POST /me/password` |
| Transactions | `GET /transactions` (search, filters, sort, pagination), `POST`, `PATCH /{id}`, `DELETE /{id}`, `POST /transactions/bulk-categorize`, `GET /transactions/export.csv` |
| Imports (CSV/PDF) | `POST /imports/preview`, `POST /imports`, `GET /imports`, `DELETE /imports/{id}` (undo) |
| Categories & rules | `GET/POST/PATCH/DELETE /categories`, `GET/POST/DELETE /rules`, `POST /rules/apply` |
| Planning | `GET/PUT /budgets`, `POST /budgets/copy`, `/goals` CRUD + `/goals/{id}/contributions`, `GET /subscriptions`, `PATCH /subscriptions/{id}`, `POST /subscriptions/rescan` |
| Insights | `GET /analytics/overview?month=`, `GET /analytics/trends?months=`, `GET /notifications` |
| AI | `GET /ai/status`, `POST /ai/categorize`, `POST /ai/ask` |

## Design notes

- **Amounts are signed:** positive is money out, negative is money in. Categories have a *kind* (expense, income or transfer); transfers and manually excluded rows are left out of totals so card-bill payments aren't double counted.
- **Caching:** analytics responses are cached in Redis under a per-user version key. Any write bumps the version, so invalidation is O(1) and never stale.
- **AI safety:** categorisation uses structured output with an enum of the user's categories, so the model can't invent one. Answers are rendered by a Markdown renderer that builds React elements and never injects HTML. Safety blocks, quota limits and API errors map to clear 503 messages.
- **Sessions:** the access token lives 15 minutes in JS memory (never `localStorage`, so XSS can't steal a long-lived credential). The refresh token is an `httpOnly` cookie scoped to `/api/auth`; each refresh rotates it, and replaying an old one revokes the whole family (token-theft detection).
- **Heuristics, not advice:** categorisation, subscription and anomaly detection can be wrong; everything is editable or dismissible.

## Privacy

Statements are stored in your own PostgreSQL database. AI features are off unless the server has an API key. When they're on, *Categorise with AI* sends merchant names and descriptions of uncategorised transactions, and *Ask SpendWise* sends aggregated totals only. Before exposing a deployment publicly, set a strong `SECRET_KEY`, use HTTPS, and change the demo settings.
