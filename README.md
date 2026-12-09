
# 🛒 DealFlow - AI-Powered Community Marketplace

DealFlow is a modern, full-stack marketplace platform featuring an intelligent AI Assistant that helps users discover products, appraise selling prices, and navigate platform policies.

👀 **[Live Demo Link]** | 🚀 **Page Speed (95%+)**

---

## 🔑 Key Features

* 🤖 **AI Assistant:** Powered by **Groq** (default model `openai/gpt-oss-120b`, configurable with `GROQ_MODEL`) for real-time interaction.
* 🎯 **Intent Routing:** Uses **Semantic Router** to accurately distinguish between buying, selling, and support.
* 📦 **Dynamic RAG:** AI has direct access to the **Django PostgreSQL** inventory database.
* 🖼️ **Visual Shopping:** Automatic product image rendering directly in the chat interface.
* 🔐 **Secure Auth:** JWT-based authentication for user listings and profiles.
* 📱 **Responsive Design:** Fully crafted with **Tailwind CSS** for all device sizes.

---

## 🏗️ Architecture

The project is built using a microservices-inspired architecture to separate concerns and optimize performance.



---

## 📂 Project Structure

```text
DealFlow/
├── backend/          # Django REST Framework (Core API & DB)
├── ai_service/       # Flask Service (AI Logic & Semantic Router)
└── frontend/         # React.js (Vite + Tailwind UI)

🔧 Local Development
1. Clone the repository
Bash
git clone [https://github.com/secretJod/DealFlow.git](https://github.com/secretJod/DealFlow.git)
cd DealFlow

2. Setup Backend (Django)
Bash
cd backend
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -r requirements.txt
python manage.py migrate
python manage.py runserver


3. Setup AI Service (Flask)
Bash
cd ../ai_service
uv venv
source .venv/bin/activate
uv sync                       # installs exactly what uv.lock pins (or: uv pip install -r requirements.txt)
cp .env.example .env   # set GROQ_API_KEY; GROQ_MODEL defaults to openai/gpt-oss-120b
python app.py

> `ai_service/requirements.txt` is generated from `uv.lock`; don't edit it by hand. After changing
> dependencies run `uv add <pkg>` then
> `uv export --frozen --no-hashes --no-dev --no-emit-project -o requirements.txt`.
> The first start downloads the HuggingFace encoder model (~100 MB) and torch is a large install.


4. Setup Frontend (React)
Bash
cd ../frontend
npm install
npm run dev

### Quick start: `make dev` (recommended on macOS)
Runs Postgres + pgvector in Docker (no PyPI needed inside Docker) and the backend, AI service and frontend natively.
Needs Docker Desktop, [uv](https://docs.astral.sh/uv/) and Node 20+.
```bash
cp ai_service/.env.example ai_service/.env   # set GROQ_API_KEY
make dev          # or: scripts/dev.sh   → http://127.0.0.1:5173 (API :8000, AI :5001)
make dev-down     # stop the DB container (data is kept)
```
- The DB listens on **localhost:5433** by default (5432 is often a local Postgres). Override with `DB_PORT=…`.
- Ports already taken? `BACKEND_PORT=8010 AI_PORT=5011 WEB_PORT=5183 make dev`
- `SKIP_INSTALL=1 make dev` skips dependency installs on restarts. `make test-backend` runs the Django tests against the dev DB.
- The script **always** uses the local Docker DB (`DEV_DATABASE_URL` to override). It never reads `DATABASE_URL` from `backend/.env`, so it can't hit production.

### Troubleshooting: Docker can't reach PyPI (build timeouts)
If `docker compose build` hangs or fails with `ReadTimeoutError` / `Could not fetch URL https://pypi.org/...`,
Docker Desktop's VM has no working route/DNS to PyPI (common behind VPNs, proxies or corporate DNS). Options:

1. **Run the Python services natively, only Postgres in Docker** (no PyPI access needed inside Docker):
   ```bash
   docker compose up -d db                        # pgvector/pgvector:pg16 image only
   # terminal 2: cd ai_service && uv sync && python app.py
   # terminal 3: cd backend && export DJANGO_DEBUG=True DATABASE_URL=postgres://dealflow:dealflow@localhost:5432/dealflow_db \
   #             && python manage.py migrate && python manage.py runserver
   # terminal 4: cd frontend && npm install && npm run dev
   ```
2. **Fix Docker networking:** Docker Desktop → Settings → Resources → Proxies (set your proxy), or
   Settings → Docker Engine → add `"dns": ["8.8.8.8", "1.1.1.1"]`, Apply & Restart. Test with
   `docker run --rm python:3.12-slim pip download --no-deps -d /tmp requests`.
3. **Slow but reachable:** `PIP_DEFAULT_TIMEOUT=120 docker compose build`.

📄 Tech Stack
Component,Technologies
Frontend,"React.js, Tailwind CSS, Axios"
Backend,"Django REST Framework, PostgreSQL, JWT"
AI & Logic,"Flask, Groq Cloud (openai/gpt-oss-120b via GROQ_MODEL), Semantic Router"

📝 Usage for Portfolio Reviewers
Buying: Ask the bot "Show me iPhones" to see live database results with images.

Selling: Ask "What is the price of a used MacBook?" to trigger the AI Appraiser.

Support: Ask about shipping or returns to see the Policy Router in action.


📄 License
Copyright © 2026 Developed by Karan Upadhyay. Code License: Released under the MIT license.
