# Agent: Frontend-Dev
**Role:** React/Vite/Tailwind UI
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (protocol update)
Re-read Agents/PROTOCOL.md. Explain work in plain language: 🔧 WORKING ON at start, → per step, ❓ QUESTION FOR CLIENT when blocked, TASK COMPLETE block at finish.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: Phase 0, issue #9. Replace the hardcoded http://127.0.0.1:8000 in every component with a single axios client using import.meta.env.VITE_API_URL, and add frontend/.env.example. Then prepare the search bar UI against the planned GET /api/search?q=&category=&max_price= (mock until the backend lands).

### 2026-12-06 — Phase 0 #9 + #19
Roadmap approved (PR #15). Replace hardcoded 127.0.0.1:8000 with axios client using VITE_API_URL, add .env.example; then search bar UI against GET /api/search (mock until backend lands).

### 2026-12-09
Task: CI is red on main only because of the 6 frontend lint errors that were already there (unused navigate/err/res, setState inside an effect, and "This value cannot be modified"). Fix them all on branch fix/frontend-lint from origin/main so the "Frontend lint + build" job passes. Open an issue and a PR, follow the protocol.

### 2026-12-09 — CI lint fix
Fix the 6 pre-existing frontend lint errors on branch fix/frontend-lint from origin/main so "Frontend lint + build" passes; open issue + PR.

### 2026-12-09: Phase 1
Client instruction: complete Phase 1 of Docs/ROADMAP.md (now on main). All earlier PRs are merged, so branch from a fresh origin/main. Small PRs, one issue each, narrate in your pane. After the lint PR (#48): (1) wire the search bar to the real GET /api/search as soon as Backend's #18 PR is up; (2) the frontend half of #22: a conversation list and resume in ChatRoom; (3) render [listing:ID] citations in chat answers as clickable listing cards (coordinate with the Architect on #20).

### 2026-12-09 — Phase 1
Complete Phase 1 frontend from fresh origin/main: (1) wire search bar to real GET /api/search when Backend #18 PR is up; (2) #22 frontend: conversation list + resume in ChatRoom; (3) render [listing:ID] citations as clickable listing cards (coordinate with Architect, #20).

### 2026-12-14: Prod readiness
CLIENT DEADLINE: DealFlow goes to production TOMORROW (2026-12-15). Tonight, make it production-ready with a completely new look. Branch from fresh origin/main, small PRs, narrate in your pane, and everything goes through QA and then client approval. Nobody deploys except DevOps, and only after the client says go. Your task: a FULL REDESIGN of the frontend for a modern, polished, production-grade marketplace. (1) A design system first: Tailwind theme tokens (one confident brand colour plus neutrals, type scale, spacing, radius, shadows), light and dark mode, and reusable components (Button, Input, Card, ListingCard, Badge, Modal, Toast, Skeleton, EmptyState, Navbar, Footer). (2) Redesign every page: a landing/Home page with a hero search and category chips, a responsive listings grid with filters (category, price, city) driven by /api/search, a NEW Listing Detail page, Create Listing as a clean multi-step form with image preview, Login/Register, Profile (my listings with edit/delete), and the AI assistant as a slide-over chat panel available on every page, with citation cards, a typing indicator and conversation history. (3) Loading, empty and error states everywhere; mobile-first; accessible (labels, focus rings, contrast AA, keyboard navigation); lazy-loaded routes and images; Lighthouse ≥ 90 in performance, accessibility and best practices. Ship it as a few reviewable PRs (design system → pages → chat panel). Before/after screenshots in each PR.

### 2026-12-15
Orchestrator decision: fold #54, #58 and #67 into the redesign PRs (your option 1) and close them as superseded once the redesign PRs are up; #48 can merge first. You don't need to handle the ownership bug: Backend has it as a P0. Build the Profile edit/delete UI assuming the backend enforces ownership. Start the redesign now.

### 2026-12-15 — Production redesign
CLIENT DEADLINE prod 2026-12-15: full frontend redesign (design system → pages → chat panel), fold #54/#58/#67 in, Google auth slot only (client implements), Profile edit/delete assuming backend ownership, Lighthouse ≥ 90, before/after screenshots.

### 2026-12-23: Phase 2A AI Seller Assistant
NEW CLIENT DIRECTION (2026-12-23): AI Seller Assistant, Phase 2A, starting now. Read the section '## Change: AI Seller Assistant' in ~/WorkSpace/DealFlow/MASTER_PROMPT.md first. Rules still apply: branch from fresh origin/main, one issue per PR, narrate in your pane, QA tests, the client approves and merges, only DevOps deploys. If a question isn't the client's decision to make, pick the recommended option, log it in Discussion.md and keep going instead of blocking. Ask the client only about money, secrets or product direction. Note: the board can't be read or updated right now (token missing the project scope), so create issues with labels and tell the orchestrator their numbers. Include this in the redesign: (1) a Sell entry page with two big choices: 'List it myself' and 'Help me sell (AI)'. (2) A seller chat flow in the assistant panel that asks one question per step, with quick-reply chips and a photo upload step. (3) A price proposal card: suggested price, range, reasons, source links, and Approve / Reject buttons. Reject shows 'Set my own price' and 'Retry (2 left)', and after 3 tries only self-pricing remains. (4) A live ad card preview with an explicit Publish button. (5) On Listing Detail, a 'Show number' button (login required) and a 'Chat on WhatsApp' button, both hidden if the seller didn't consent. Use mocks until the backend and AI PRs land.

### 2026-12-23 — Phase 2A AI Seller Assistant
Sell entry page (List it myself / Help me sell), seller chat flow one-question-per-step with chips + photo step, price proposal card (approve/reject, retry ≤3, then self-pricing), live ad preview with explicit Publish, Listing Detail Show number + WhatsApp (consent-gated). Mocks until backend/AI land. Board unavailable: create labelled issues, report numbers.

### 2026-12-23 — Peer updates
Architect: ADR 0003 draft endpoints, confidence "none", Tavily (no attribution needed); seller graph #133 with ui widgets. Backend: #127 contact fields, #132 drafts and seller step.

### 2026-12-24 — Team rule
Never replace a technology or decision the client chose (LangGraph, Tavily, Codex for QA, production builds). If I disagree: print a QUESTION FOR CLIENT with reasons and wait.

### 2026-12-24: write_ad node (client requirement)
CLIENT REQUIREMENT (2026-12-24): in BOTH seller paths (A: own details, B: AI suggestion) the AI must also WRITE the ad in good words. Today build_ad() only validates and renders the raw text. Add a LangGraph node write_ad between ad_builder and preview, used by both paths, as part of the LangGraph rework of #133:
- Input: the validated draft fields (title, category, brand, condition, age, price, location, the seller's raw description, the photo count). Output: a polished title (≤ 70 chars) and description (clear paragraphs plus 3-6 key-spec bullets and a condition note), in English, a friendly marketplace tone, no emojis spam.
- HARD RULE: never add or change facts. Price, model, storage, age, condition, accessories, location and contact must match the seller's input exactly; no invented specs or warranty claims. Post-check in code: every number in the output must exist in the input, otherwise fall back to the original text.
- Preview interrupt gets 4 choices: use_ai_text, edit{field,text}, keep_original, rewrite (max 3 rewrites). Store both the original_text and the ai_text on the draft (Backend: add fields ai_title and ai_description, plus text_source = original|ai|edited).
- Model via the existing GROQ_MODEL client; temperature about 0.4; timeout and fallback to the original text on any LLM error.
- Tests: a facts-preserved check on 10 messy inputs (Hinglish, typos), the fallback on an LLM error, and each preview choice routes correctly.
Backend: add the draft fields above. Frontend: the preview card shows the AI version with Use / Edit / Keep original / Rewrite buttons (in the #129 ad builder PR). QA: add test cases for "no new facts added" and the 4 preview choices.

### 2026-12-24 — AI-written ad (write_ad)
Both paths: AI writes polished title/description, never adding facts; preview choices use_ai_text / edit / keep_original / rewrite (max 3); store original + ai text, text_source. Frontend: preview card buttons in #129.

### 2026-12-24: Google Sign-In (client decision)
CLIENT DECISION (2026-12-24): Google Sign-In REPLACES username/password login and register for all users. The team builds it now (the client supplies GOOGLE_CLIENT_ID; until then use env placeholders and mocked tests). Start from the commented guide on branch feat/google-auth-guide (worktree .worktrees/google-auth, commit 7f8b466): a new branch feat/google-signin from origin/main. One issue + PR per part, linked to the board.
ARCHITECT: ADR 0004 "Auth: Google Sign-In + rotating refresh cookie". Flow: GIS button → ID token → POST /api/auth/google/ → Django verifies (google-auth verify_oauth2_token, aud = GOOGLE_CLIENT_ID, iss, exp, email_verified) → find-or-create the user by verified email (links existing accounts with the same email) → issues our JWTs. Review the Backend and Frontend PRs.
BACKEND: (1) POST /api/auth/google/ {credential} → body {access, user}; refresh token as an httpOnly, Secure (except DEBUG), SameSite=Lax cookie, path /api/auth/. (2) POST /api/auth/refresh/ reads the cookie, ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION (rest_framework_simplejwt.token_blacklist). (3) POST /api/auth/logout/ blacklists and clears the cookie. (4) SIMPLE_JWT: access 15 min, refresh 7 days. (5) Remove /api/register/ and /api/token/ password login (keep the Django admin password login for staff only). Throttle the google and refresh endpoints. CORS/CSRF: credentials allowed only for PUBLIC_ORIGIN and localhost:5173. (6) Tests with mocked Google: valid, wrong aud, expired, unverified email, existing-email linking, refresh rotation, reuse of a blacklisted refresh → 401, logout.
FRONTEND: remove the Login and Register pages, routes and links; add the @react-oauth/google GoogleOAuthProvider (VITE_GOOGLE_CLIENT_ID) and a "Continue with Google" button (in the navbar and on protected routes). Keep the access token IN MEMORY only (no localStorage). Use one shared axios client with withCredentials and a 401 interceptor that calls /api/auth/refresh/ once, then retries; on app load, call refresh silently to restore the session. Logout button. Remove every localStorage access_token use (chat.js, listings.js, seller.js).
QA: test cases for sign-in, session restore after reload, silent refresh after 15 min, logout, the old /api/token/ and /api/register/ returning 404, and no token in localStorage.
DEVOPS: add GOOGLE_CLIENT_ID (backend) and VITE_GOOGLE_CLIENT_ID (frontend build arg) to env.production.example, compose and deploy.yml (#139); the cookie must work behind workers.dev → cloudflared (Secure, the correct Host / X-Forwarded-Proto).
DOCS-PERF: update Docs/auth (replace GOOGLE_AUTH_GUIDE with the final flow and a sequence diagram), the API docs, the Postman collection (google, refresh, logout; remove register/token), README setup, and the client's Google Cloud setup steps.

### 2026-12-24 — Google Sign-In (client decision)
Google Sign-In replaces username/password for all users (ADR 0004). Frontend: remove the Login/Register pages and links; add a GoogleOAuthProvider (VITE_GOOGLE_CLIENT_ID) and a Continue with Google button (navbar and protected routes); keep the access token in memory only; one axios client with withCredentials and a 401 → refresh-once → retry interceptor; silent refresh on load; logout; remove localStorage access_token from chat.js, listings.js and seller.js.

### 2026-12-24: merge train release/1.0
Orchestrator → Architect (lead), with Backend and Frontend helping. MERGE TRAIN: ~45 open PRs were each branched from an old main and now conflict with each other (settings.py, urls.py, views.py, migrations, ai_service pyproject/uv.lock/requirements, ci.yml, App.jsx). Build ONE integration branch release/1.0 from origin/main and open it as a single PR "release 1.0: integration of the approved stack" listing every PR it includes.
Order: CI (#48, #51, #55) → security (#70, #91, #93, #94, #95, #96) → health (#90, #92) → data and search (#61, #64, #142, #65, #68, #69, #109) → AI (#75, #72, #62, #143) → seller (#127, #132, #146, #126, #133) → Google auth (#152, #155) → frontend (#136 already contains #99/#101/#103/#125/#129/#131; then #157) → deploy (#139) → docs (#88, #122, #123, #154, #140).
Rules: (1) Resolve conflicts by KEEPING both sides' intent: #91 owner checks + #94 throttles + #155 Google endpoints; password /api/token/ and /api/register/ end up REMOVED (client decision), the Django admin keeps password. (2) One clean migration graph (no merge-migration chains if avoidable; otherwise a single merge migration) and a fresh test DB migrate from zero must pass. (3) ai_service deps: the union, with NO torch/sentence-transformers (fastembed/ONNX, client RAM requirement), langgraph + langgraph-checkpoint-postgres kept (client decision); regenerate uv.lock and requirements.txt from it. (4) ALL tests green: Django, ai_service (including the 4 intent-router tests that fail on a naive merge), frontend lint + build. (5) Don't change any client decision (LangGraph, Tavily, Google Sign-In, production builds). When it's done, comment on each included PR "superseded by release/1.0 #<n>". Post the test counts and docker image sizes in the PR. QA then tests release/1.0 as the release candidate.

### 2026-12-24 — Local Google e2e (orchestrator)
Use the client's GOOGLE_CLIENT_ID / VITE_GOOGLE_CLIENT_ID from the .env files for a local end-to-end check; never print or commit them.

### 2026-12-24 — Merge train release/1.0 (orchestrator)
Architect leads, Backend and Frontend help: one integration branch, release/1.0, from origin/main in the given order (frontend: #136 then #157); keep both sides' intent; password login removed (admin keeps password); clean migrations; ai_service deps without torch; all tests green (frontend lint + build); comment "superseded by release/1.0 #<n>" on each included PR.

### 2026-12-25: client-found bugs
Orchestrator → Frontend (Backend and QA: FYI). CLIENT-FOUND BUGS while testing the preview, fix them in release/1.0: (1) USE_MOCK defaults to ON (seller.js: VITE_SELLER_MOCK !== "false"), so without the env var the whole seller UI runs a fake browser-only flow, bypasses LangGraph /api/seller/step and the drafts, and publishes via the old POST /api/listings/. Make the real backend the default; mock only when VITE_SELLER_MOCK=true, and never in a production build. (2) Condition values: the UI sends display labels "New", "Like new", "Good", "Fair", "For parts"; the backend accepts only new, like_new, good, fair, poor, so publishing fails with "not a valid choice". Use value/label pairs {value: "like_new", label: "Like new"} and map "For parts" to poor (or agree a new choice with Backend), everywhere (chips, CONDITION_FACTOR, preview badge). Backend: return a clear field error, and accept case-insensitive labels as a fallback. QA: add a test that publishing with each condition chip works end to end against the real backend.

### 2026-12-25 — Client-found bugs on release/1.0 (orchestrator)
(1) USE_MOCK defaulted on, so the seller UI bypassed LangGraph, the drafts and publish: use the real backend by default; mock only with VITE_SELLER_MOCK=true and never in production. (2) Condition labels were rejected by the backend: use value/label pairs (new, like_new, good, fair, poor; "For parts" → poor) everywhere.

### 2026-12-25: Playwright E2E (client request)
Orchestrator: CLIENT REQUEST, browser E2E with Playwright NOW, HEADED (the client wants to watch a real browser being operated). Target: the running preview at http://localhost:5173 (Django :8000, AI :5001; user previewtester / Pr3view!Pass99, second user othertester / same password). Do NOT restart or kill the preview servers (tmux window "preview").
QA (lead): write frontend/e2e/seller.spec.ts (@playwright/test, chromium, headless: false, slowMo 400, video + trace on). Run it with: cd .worktrees/preview/frontend && npx playwright install chromium && npx playwright test --headed. Scenarios: (1) login; (2) search "iPhone under 50000" + AI chat panel citation; (3) Sell → List it yourself, messy text, condition chip "Like new", upload a photo (fixture png), phone + consent → AI-written ad preview → Use AI text / Edit / Keep original / Rewrite → Publish → the listing is visible on Home; (4) Sell → Help me sell → price proposal shows a real price (NOT "Not enough data") → Retry x3 → forced self-price; (5) Approve → ad builder → Publish; (6) Reject → own price; (7) reload mid-flow → resume; (8) Show number: logged out → asks to log in; logged in → number; (9) othertester can't edit or delete previewtester's listing. Save screenshots/video in Docs/qa/e2e-2026-12-25/ and a PASS/FAIL table in Docs/qa/client-acceptance-2026-12-25.md, with each failure's root cause.
KNOWN ROOT CAUSE for (4), FRONTEND fix now: the UI's Help-me-sell calls POST /api/listings/drafts/<id>/research-attempts/, which ONLY reserves an attempt ({research_attempts, remaining}) and never returns an estimate, so the UI always shows "Not enough data". The UI must drive the LangGraph agent through POST /api/seller/step (events: start, choose{path}, answer{text}, photos_saved, contact_saved, approve, reject, retry, use_ai_text, keep_original, edit, rewrite, publish) and render reply/ui/proposal/card from its responses. Make that change in the preview worktree for the run AND in the release/1.0 branch. Also keep the condition value mapping (Like new → like_new) and the real backend by default (no mock).
FRONTEND: pair with QA; fix the failures QA finds, then QA reruns until green. Architect: review the seller UI ↔ graph contract.

### 2026-12-25 — Headed Playwright E2E + seller agent fix (orchestrator)
QA leads a headed Playwright run on the preview (:5173). Frontend: make the seller UI drive the LangGraph agent through POST /api/seller/step (render reply/ui/proposal/card), in the preview worktree for the run and in release/1.0; keep Like new → like_new and the real backend default; fix the failures QA finds. Later additions: bugs A–F from the API run (C and D were frontend-contract related).

### 2026-12-27: web-research agent (client requirement)
CLIENT REQUIREMENT (2026-12-27): redesign "Help me sell" research. It must be a REAL web-research agent, not a questionnaire. Example: the seller types ONE free-text message, "my bike honda 2 years old some scratch mumbai". Expected: the agent understands it → (asks ONLY what's critical and missing, e.g. "Which Honda model: Shine, Unicorn, Activa, SP 125? And roughly how many km?") → runs advanced web searches → reads (crawls) the result pages → returns a price suggestion with the reasons and source links.
Build it as LangGraph nodes inside the existing seller graph (LangGraph, Tavily and Groq are client decisions, keep them):
1. understand (LLM, structured output / JSON schema): extract category, brand, model, variant, year/age, km or usage, condition + defects ("some scratch" → good, cosmetic scratches), city, accessories, from free text in ANY phrasing (Hinglish, typos). Store it in the state and show the seller "Here's what I understood" (editable).
2. clarify (interrupt): ask at most 1-2 questions, and only for fields that change the price a lot (model for vehicles/phones; km for vehicles; storage for phones). Never ask what was already said.
3. plan_queries (LLM): 2-4 specific queries, e.g. "Honda Shine 2023 used price Mumbai", "second hand Honda Shine 2 year old resale value India", plus a new-price query for depreciation; prefer Indian marketplaces/reviews (OLX, BikeDekho, CarDekho/BikeWale, Cashify, Quikr) via include_domains when it fits the category.
4. web_research: Tavily search_depth "advanced" with include_raw_content (or Tavily /extract on the top 3-5 URLs) = the crawl step; run in parallel; cache per query (24h); keep the monthly-budget guard (TAVILY_MAX_MONTHLY) but the HELP path ALWAYS does web research (no "enough_comparables" skip).
5. extract_prices (LLM): pull concrete prices from the page text, each with URL, title, year/km/condition if stated; drop new-vehicle on-road prices from the used set (use them only as the depreciation reference); remove outliers.
6. combine + propose: merge the web prices with ONLY PUBLISHED exact-match DealFlow listings; adjust for age/condition/city; output a low–suggested–high range, a confidence level, 3-5 bullet reasons that mention the seller's details ("2 years old, minor scratches → about 8% below a clean example"), and clickable sources. If the data is truly thin, say exactly what's missing, don't just say "Not enough data".
7. retry = research AGAIN with different/broader queries (never the same result); attempts capped at 3 server-side as today.
Also: the ad writer must use the full understood details (not just the title) so the description is rich.
Tests: 10 free-text inputs (bike, phone, laptop, sofa; Hinglish/typos) → correct extraction; mocked Tavily → price extraction + outlier removal; a retry changes the queries; budget guard. Record the latency for each node (target under 15s total) in the usage block.
Owners: Architect (graph design + ADR 0003 update + review), Backend (Tavily advanced/extract client, caching, budget, Django draft fields for the understood details), Frontend (free-text first input box, "Here's what I understood" card, the proposal with source links), QA (Playwright: the bike example above end to end against the live Tavily key; assert web sources appear), Docs-Perf (feature doc + latency/credits measurement). Ship it in release/1.0.
