# 🛒 DealFlow: AI-powered community marketplace

[![Demo status](https://img.shields.io/website?url=https%3A%2F%2Fdealflow.shares.zrok.io%2Fapi%2Fhealth%2F&label=demo&up_message=live&down_message=launching%20soon&up_color=brightgreen&down_color=orange)](https://dealflow.shares.zrok.io)
[![CI](https://github.com/secretJod/DealFlow/actions/workflows/ci.yml/badge.svg)](https://github.com/secretJod/DealFlow/actions/workflows/ci.yml)

**Live demo: https://dealflow.shares.zrok.io (launching soon)**

> 🚧 **Actively developed.** DealFlow 2.0 (real retrieval-augmented search, private chat history, a redesigned UI and an AI Seller Assistant) is being built in the open. See the [roadmap](Docs/ROADMAP.md) for what's done and what's next.

DealFlow is a full-stack marketplace where people post items for sale, browse listings, and chat with an AI assistant that helps them find products, get a price idea for something they want to sell, and answers questions about platform policies.

## 🎬 Demo

![DealFlow demo: AI seller broker with live web research, then the AI buyer deal agent](Docs/demo/dealflow-demo.gif)

▶️ Full-quality video (2 min): [Docs/demo/dealflow-demo.mp4](Docs/demo/dealflow-demo.mp4)

| Sell with AI: price from live web research, with sources | Published in one conversation | Buy with AI: deals within your budget |
|---|---|---|
| ![Seller price proposal with sources](Docs/demo/seller-price-with-sources.png) | ![Seller ad published](Docs/demo/seller-published.png) | ![Buyer deal cards](Docs/demo/buyer-deals.png) |

**What you're seeing** (recorded on the `release/1.0` build with real Groq and Tavily calls):
1. **Seller:** *"Honda Shine hai, 2 saal purani, thode scratches, Mumbai"*. The LangGraph agent understands Hinglish, asks only what matters (km, papers), then searches OLX, BikeWale and BikeDekho live. It proposes a price with reasons and clickable sources, collects the photo and contact (with consent), and publishes only when the seller clicks.
2. **Buyer:** *"second hand bike for college in Mumbai, budget 45 to 60k"*. The deal agent ranks real listings, explains each pick, and refines ("Cheaper", "Only Mumbai").
3. Both run under one **LangGraph supervisor** with specialised agents (intake, pricing, research, listing search, deal ranking, ad writing, moderation).

Demo listings and photos are placeholder test data in a throwaway database.

---

## ✨ Features

**Available today (on `main`)**
- 🔐 **Accounts:** register and log in with JWT (access + refresh tokens).
- 📦 **Listings:** create a listing with a photo, browse all listings, view one, edit or delete it. (Cloudinary photo storage is configured but not active on Django 6 yet; the fix is #84/#89.)
- 🤖 **AI assistant:** a chat backed by a Groq-hosted LLM (model set with `GROQ_MODEL`, default `openai/gpt-oss-120b`). A Semantic Router sends each message to one of three modes:
  - **Buy:** answers from the current listings in the database, including product images.
  - **Sell:** suggests an asking price.
  - **Support:** answers shipping and returns questions.
- 🧠 **Per-user chat memory:** for logged-in users, each conversation is kept separately (in the AI service's memory for now, so it's lost on restart).
- 🗄️ **PostgreSQL with pgvector** enabled and an embedding table ready for vector search.

**In progress for 2.0** (open pull requests, see the [roadmap](Docs/ROADMAP.md))
- 🔎 Hybrid search: vector + full-text, with filters (`GET /api/search`).
- 📚 Real RAG: the assistant retrieves the top matching listings and cites them, instead of reading the whole inventory.
- 💬 Saved conversations you can list and resume.
- 🔑 **Google Sign-In replaces username/password** (client decision 2026-12-24). The access token is kept in memory and the refresh token in an httpOnly cookie ([auth doc, PR #154](https://github.com/secretJod/DealFlow/pull/154)).
- 🧑‍💼 AI Seller Assistant: a guided ad builder, plus price research on comparable listings and the web ([feature doc, PR #123](https://github.com/secretJod/DealFlow/pull/123)).
- 🎨 Redesigned UI with dark mode.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    U[Browser] --> F["Frontend<br/>React + Vite + Tailwind"]
    F -->|REST + JWT| D["Backend<br/>Django REST Framework :8000"]
    D --> P[("PostgreSQL 16<br/>+ pgvector")]
    D -->|"chat: message + context"| A["AI service<br/>Flask :5001"]
    A --> R["Semantic Router<br/>(buy / sell / support)"]
    A -->|LLM call| G["Groq API<br/>GROQ_MODEL"]
```

The planned 2.0 target architecture (hybrid retrieval, re-ranking, a stateless AI service and conversation tables) is in the [roadmap](Docs/ROADMAP.md#target-architecture-end-of-phase-3), and the decisions behind it are in [`Docs/adr/`](Docs/adr/).

---

## 🧰 Tech stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, Vite, Tailwind CSS, Axios, React Router |
| Backend | Django 6, Django REST Framework, SimpleJWT, PostgreSQL 16 + pgvector, Cloudinary |
| AI service | Flask, Groq API, Semantic Router (HuggingFace encoder) |
| Dev & CI | Docker Compose, GitHub Actions, uv, npm |

---

## 🚀 Run it locally

**Prerequisites:** Option A needs only **Docker** with Compose **v2.24+** (Docker Desktop on macOS/Windows). Option B also needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and Node 20. API keys are optional: without a [Groq key](https://console.groq.com/keys) the AI replies that it's unavailable, and without Google IDs sign-in is off. Full guide: [`Docs/run-locally.md`](Docs/run-locally.md).

### Option A: everything in Docker (one command)
```bash
git clone https://github.com/secretJod/DealFlow.git && cd DealFlow
make up            # needs Docker Compose v2.24+ (env_file required:false); same as: docker compose up --build -d --wait
```
After about 30 s (the first build takes longer), open http://localhost:5173. The API is at :8000 and the AI service at :5001. Migrations run when the backend starts, and healthchecks start the services in order (db → ai → backend → frontend).
Optional keys: each service reads its own `.env` file if it exists. Copy the matching `.env.example`, then put `GROQ_API_KEY`/`TAVILY_API_KEY` in `ai_service/.env`, `GOOGLE_CLIENT_ID` in `backend/.env`, and `VITE_GOOGLE_CLIENT_ID` in `frontend/.env`. `INTERNAL_API_TOKEN` is set once by compose for both services: it defaults to a local dev value, and you can override it in the root `.env`.
Shortcuts: `make logs`, `make down`, `make createsuperuser` (admin password login), `make clean` (also deletes the DB).
Code changes reload live: Vite HMR, Django runserver and the Flask debug server.

### Test a PR in GitHub Codespaces (3 clicks, nothing to install)
1. Open the PR (or the `release/1.0` branch) on GitHub, then click **Code**.
2. Open the **Codespaces** tab and click **Create codespace on <branch>**. The 4-core machine is chosen automatically.
3. Wait for the first build, about 5–8 min (restarts take about 1 min). The app opens in a new tab at `https://<codespace>-5173.app.github.dev`.

The admin test user is `qa` at `/admin/`. Its password is the `DEALFLOW_TEST_PASSWORD` Codespaces secret; if that isn't set, it's in `.devcontainer/.test-password` inside the codespace.
Keys (`GROQ_API_KEY`, `TAVILY_API_KEY`, `GOOGLE_CLIENT_ID`, `DEALFLOW_TEST_PASSWORD`) are **Codespaces repository secrets**. They are never committed. Add them in repo **Settings → Secrets and variables → Codespaces → New repository secret**.
Google Sign-In: every codespace has its own URL, so add `https://<codespace>-5173.app.github.dev` under Google Cloud → Credentials → your OAuth client → *Authorized JavaScript origins*. Otherwise, use the `qa` admin login.
Quota: the free personal plan covers 120 core-hours a month, which is about 30 h on 4 cores, plus 15 GB of storage. Set **Default idle timeout = 30 min** at github.com/settings/codespaces, and **stop or delete** codespaces when you're done.
Details (ports, secrets, test user, Google, quota, logs): [`Docs/codespaces.md`](Docs/codespaces.md).

### Option B: database in Docker, apps on your machine
```bash
docker compose up -d db                     # Postgres 16 + pgvector on :5432 (DB_PORT=5433 if 5432 is taken)

# Backend
cd backend
cp .env.example .env                        # DJANGO_DEBUG=True is already set
# set DATABASE_URL=postgres://dealflow:dealflow@localhost:5432/dealflow_db in .env
uv venv && uv pip install -r requirements.txt
set -a && source .env && set +a             # Django does not load .env by itself
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver        # http://localhost:8000

# AI service (new terminal)
cd ai_service
cp .env.example .env                        # set GROQ_API_KEY
uv sync && uv run python app.py             # http://localhost:5001 (first start downloads a ~100 MB encoder model)

# Frontend (new terminal)
cd frontend
npm install && npm run dev                  # http://localhost:5173
```

### Google Sign-In
Sign-in uses Google only. Create an OAuth **Web** Client ID (steps: [`Docs/auth/google-sign-in.md`](Docs/auth/google-sign-in.md#3-client-setup-google-cloud-one-time-about-10-minutes)), add `http://localhost:5173` as an authorized JavaScript origin, then put the **same** ID in both env files:
```bash
# backend/.env
GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com
# frontend/.env (read at build time, so restart `npm run dev` after changing it)
VITE_GOOGLE_CLIENT_ID=<id>.apps.googleusercontent.com
```
For Option A, put them in those `.env` files and run `make up` again. Shell exports are **not** read. The backend tests mock Google, so they run without a real ID.

All environment variables are documented in [`Docs/environment.md`](Docs/environment.md).

<details>
<summary>Troubleshooting: Docker can't reach PyPI (build timeouts)</summary>

If `docker compose build` hangs or fails with `ReadTimeoutError` / `Could not fetch URL https://pypi.org/...`, Docker Desktop's VM has no working route or DNS to PyPI (common behind VPNs, proxies or corporate DNS). Options:

1. Use **Option B** above: only Postgres runs in Docker, so no PyPI access is needed inside Docker.
2. **Fix Docker networking:** Docker Desktop → Settings → Resources → Proxies, or Settings → Docker Engine → add `"dns": ["8.8.8.8", "1.1.1.1"]`, then Apply & Restart.
3. **Slow but reachable:** `PIP_DEFAULT_TIMEOUT=120 docker compose build`.

`ai_service/requirements.txt` is generated from `uv.lock`, so don't edit it by hand. After changing dependencies: `uv add <pkg>`, then `uv export --frozen --no-hashes --no-dev --no-emit-project -o requirements.txt`.
</details>

---

## 🧪 Try the assistant

Open the chat (log in so it remembers your conversation), then try:
- **Buy:** "Show me iPhones": answers from the listings in the database, with images.
- **Sell:** "What should I ask for a used MacBook Air M1?": a suggested price.
- **Support:** "How long does shipping take?": the policy answer.

---

## 📚 Documentation

| Doc | What's in it |
|---|---|
| [`Docs/ROADMAP.md`](Docs/ROADMAP.md) | DealFlow 2.0 phases and goals |
| [`Docs/api/README.md`](Docs/api/README.md) | REST API reference |
| [`Docs/postman/`](Docs/postman/) | Postman collection + local environment |
| [`Docs/environment.md`](Docs/environment.md) | Environment variables |
| [`Docs/metrics/baseline.md`](Docs/metrics/baseline.md) | Measured performance baseline and how to reproduce it |
| [`Docs/adr/`](Docs/adr/) | Architecture decision records |

Performance numbers are published only when they've been measured, with the exact commands, in [`Docs/metrics/`](Docs/metrics/).

---

## 📄 License

Copyright © 2026 Karan Upadhyay. Released under the MIT license.
