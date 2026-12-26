# Agent: Backend-Dev
**Role:** Django DRF API, models, auth, DB
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 (cont.): 2026-12-06
Task: GitHub issue #6. The AI chat memory in ai_service/app.py is one global list shared by every user. Scope chat history per user (Django already knows the JWT user, so pass a user/session id to Flask and key the memory on it, with a size cap). Branch fix/6-per-user-chat-memory from origin/main, run board.sh move 6 "In Progress", open a PR with "Closes #6", move it to "In Review", ask QA to verify, log in Discussion.md, then print the TASK COMPLETE block.

### Session 1 — 2026-12-06 (task 2)
Issue #6: scope the AI chat memory per user (Django passes the user/session id to Flask, with a size cap). Branch fix/6-per-user-chat-memory, PR "Closes #6", move the card to In Review, ask QA to verify, log in Discussion.md.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (task 3)
Protocol update: re-read Agents/PROTOCOL.md. Explain work in plain language with 🔧 WORKING ON / → step / ❓ QUESTION FOR CLIENT / TASK COMPLETE.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: once the Architect creates the P1 issues, take 'Enable pgvector + ListingEmbedding with HNSW index' and the 'Embedding pipeline (bge-small-en-v1.5)' issue. Use the pgvector Python package with a Django migration (CREATE EXTENSION vector), a backfill management command, and tests. Coordinate with DevOps on a local Postgres that has pgvector. If QA requests changes on PR #13, fix those first.

### Session 1 — 2026-12-06 (task 4)
DealFlow 2.0 roadmap (PR #15). Take the P1 issues "Enable pgvector + ListingEmbedding with HNSW index" and "Embedding pipeline (bge-small-en-v1.5)": pgvector Python package, a migration that runs CREATE EXTENSION vector, a backfill command, and tests. Coordinate with DevOps on a local pgvector Postgres. Fix any QA changes requested on PR #13 first.

### 2026-12-09 (task 5)
Bug: ai_service crashes on import when GROQ_API_KEY is unset (GroqError at module level in agents.py). Create the Groq client lazily, or start and return a 503 "AI not configured" from /chat. Open an issue, fix it on a branch, follow the protocol.

### 2026-12-09 (task 6)
Bug: Groq retired llama-3.3-70b-versatile (404 model_not_found). Read the model from GROQ_MODEL (default "openai/gpt-oss-120b") in agents.py; add it to .env.example and the README; update the "Llama 3.3" claims in the docs. Issue + PR per the protocol.

### 2026-12-09: Phase 1
Client instruction: complete Phase 1 of Docs/ROADMAP.md (now on main). All earlier PRs are merged, so branch from a fresh origin/main. Small PRs, one issue each, narrate in your pane. Answer to your question: #16 is merged, so rebase onto main. Your queue, in order: (1) #17 embedding pipeline with bge-small-en-v1.5: a post_save signal plus an embed_listings backfill command; (2) #18 GET /api/search: pgvector cosine top-k plus tsvector full-text, merged with RRF and filters for category, max_price and location; (3) the backend half of #22 (Conversation/Message models and APIs to list and resume chats); (4) #8 route UserProfileView. Write tests for each.

### 2026-12-09 (task 7)
Complete Phase 1. All earlier PRs are merged; branch from a fresh origin/main. Queue: (1) #17 embedding pipeline (post_save signal + embed_listings command), (2) #18 GET /api/search (pgvector cosine + tsvector + RRF + category/max_price/location filters), (3) backend half of #22 (Conversation/Message models + list/resume APIs), (4) #8 route UserProfileView. Tests for each. Answer: #16 is merged, so rebase onto main.

### 2026-12-09 (task 8)
Orchestrator: #59 closed as a duplicate of #49. Carry on with #17, then #18. Agree the /api/search shape with the Architect (PR #62 depends on it).

### 2026-12-13
Bot test findings for you: (1) the semantic router misroutes: 'Show me iPhones under 50000' → None, 'sell my macbook' → product_search. Add more and better utterances for the routes in ai_service/router.py (buy versus sell phrasing, 'show me X', 'do you have X', 'what price should I ask') with a small labelled test of 30+ phrases, target ≥ 90% (QA's eval will reuse it). (2) Django's /api/ai/chat/ response doesn't pass the AI's cited listing IDs to the frontend (citations=None at the API level while the AI logged cited=[50,99,21,117]), so Frontend's citation cards (#54) never get data. Pass them through. (3) The Django→AI timeout is 25s; make it configurable and return a friendlier error.

### 2026-12-13 (task 9)
Bot test findings: (1) the semantic router misroutes ('Show me iPhones under 50000' → None, 'sell my macbook' → product_search). Improve the utterances in ai_service/router.py and add a labelled test of 30+ phrases with a ≥90% target (QA's eval will reuse it). (2) /api/ai/chat/ doesn't pass the AI's cited listing ids to the frontend (citations=None) → pass them through for #54. (3) The Django→AI timeout of 25s should be configurable, with a friendlier error.

### 2026-12-14: Prod readiness
CLIENT DEADLINE: DealFlow goes to production TOMORROW (2026-12-15). Tonight, make it production-ready with a completely new look. Branch from fresh origin/main, small PRs, narrate in your pane, and everything goes through QA and then client approval. Nobody deploys except DevOps, and only after the client says go. On top of the router, citation and timeout fixes I already sent: production hardening for Django: gunicorn config, WhiteNoise for static files, GET /api/health/ (DB + pgvector + AI reachability), DRF throttling on auth and AI chat, security headers (SECURE_SSL_REDIRECT, HSTS, secure cookies) when DJANGO_DEBUG is false, a structured JSON log with request ID, and Cloudinary upload validation (type and size). Add a health endpoint to the Flask AI service as well. Tests for all of it.

### 2026-12-15
P0 SECURITY, before anything else: ListingDetailAPIView on main only checks IsAuthenticated for PUT/PATCH/DELETE, so ANY logged-in user can edit or delete ANY listing. Add an IsOwnerOrReadOnly object permission (owner == request.user), apply it to the listing detail and any other owned objects (Conversation/Message in #68 too: users must never read or resume another user's conversation), and add tests proving that user B gets 403 on A's listing and 404 on A's conversation. Open an issue labelled security and a PR, and ping QA.

### 2026-12-14/15 — Production hardening (launch 2026-12-15)
Production-ready by launch: gunicorn config, WhiteNoise, GET /api/health/ (DB + pgvector + AI), DRF throttling on auth and AI chat, security headers when DEBUG is off, JSON logs with request ID, Cloudinary upload validation (type and size), Flask health endpoint. Tests for all of it.
P0 SECURITY (client): IsOwnerOrReadOnly on listing detail; conversations never readable by other users; tests for 403 and 404; security label; ping QA.

### 2026-12-23: Phase 2A AI Seller Assistant
NEW CLIENT DIRECTION (2026-12-23): AI Seller Assistant, Phase 2A, starting now. Read the section '## Change: AI Seller Assistant' in ~/WorkSpace/DealFlow/MASTER_PROMPT.md first. Rules still apply: branch from fresh origin/main, one issue per PR, narrate in your pane, QA tests, the client approves and merges, only DevOps deploys. If a question isn't the client's decision to make, pick the recommended option, log it in Discussion.md and keep going instead of blocking. Ask the client only about money, secrets or product direction. Note: the board can't be read or updated right now (token missing the project scope), so create issues with labels and tell the orchestrator their numbers. First, if PR #91 (ownership fix) still needs work, finish it. Then your Phase 2A part, following ADR 0003 once the Architect posts it: (1) Listing fields: condition, brand, age_months, phone, whatsapp, contact_consent, price_source (self|ai_suggested), status (draft|published). (2) ListingDraft API: create and update a draft field by field with validation (INR price > 0, Indian phone numbers in E.164, images through the #96 validator), and POST /api/listings/drafts/<id>/publish/, which only the owner can call and only explicitly. (3) Contact privacy: the listing API never returns phone or WhatsApp; add GET /api/listings/<id>/contact/ for logged-in users only, throttled (e.g. 10/hour), returning the number and a wa.me link, and only when the seller consented. (4) A research-attempts counter per draft, enforced server-side at max 3. Tests for everything, including another user being unable to see a draft or publish it.

### 2026-12-23
CLIENT DECISION (2026-12-23): the research node uses the TAVILY Search API, not Brave. Reasons: 1,000 free searches/month, no credit card, and it returns cleaned page content suited to an LLM. Implement a TavilyProvider behind the SearchProvider interface (SEARCH_PROVIDER=tavily, TAVILY_API_KEY; basic search depth = 1 credit, use advanced only if needed). Keep Exa/Serper/Brave as possible future providers (interface only, no code needed now). Same guardrails: comparables first, 24h cache, at most 2-3 Tavily calls per research attempt, SEARCH_MONTHLY_LIMIT default 900 with comparables-only fallback. No Brave attribution needed. Update ADR 0003 and the issues accordingly.

### 2026-12-23 — Phase 2A: AI Seller Assistant (backend)
Listing fields (condition, brand, age_months, phone, whatsapp, contact_consent, price_source, status). ListingDraft API with field-by-field validation and explicit owner-only publish. Contact privacy (contact endpoint: auth, throttled, consent). Research attempts max 3, server-side. Tests incl. other-user isolation. Client decision: Tavily for research (relayed to the Architect). Architect additions: agent_state, /api/seller/step proxy, /api/internal/search-usage/.

### 2026-12-24
Orchestrator: production RAM budget. DevOps is switching the AI models from torch to ONNX via fastembed (same models: bge-small-en-v1.5 and the ms-marco-MiniLM reranker) to cut RAM and image size. Please make the embedding (#64) and reranker (#62) code use fastembed behind your existing interfaces, check that the vectors match the torch output (cosine above 0.99 on sample texts, so the stored embeddings stay valid), and remove torch from the production requirements.

### 2026-12-24 — Team rule (client, via the orchestrator)
Never replace a technology or decision the client chose (e.g. LangGraph, Tavily, Codex for QA, production builds). If I disagree, print a QUESTION FOR CLIENT with my reasons and wait.

### 2026-12-24: write_ad node (client requirement)
CLIENT REQUIREMENT (2026-12-24): in BOTH seller paths (A: own details, B: AI suggestion) the AI must also WRITE the ad in good words. Today build_ad() only validates and renders the raw text. Add a LangGraph node write_ad between ad_builder and preview, used by both paths, as part of the LangGraph rework of #133:
- Input: the validated draft fields (title, category, brand, condition, age, price, location, the seller's raw description, the photo count). Output: a polished title (≤ 70 chars) and description (clear paragraphs plus 3-6 key-spec bullets and a condition note), in English, a friendly marketplace tone, no emojis spam.
- HARD RULE: never add or change facts. Price, model, storage, age, condition, accessories, location and contact must match the seller's input exactly; no invented specs or warranty claims. Post-check in code: every number in the output must exist in the input, otherwise fall back to the original text.
- Preview interrupt gets 4 choices: use_ai_text, edit{field,text}, keep_original, rewrite (max 3 rewrites). Store both the original_text and the ai_text on the draft (Backend: add fields ai_title and ai_description, plus text_source = original|ai|edited).
- Model via the existing GROQ_MODEL client; temperature about 0.4; timeout and fallback to the original text on any LLM error.
- Tests: a facts-preserved check on 10 messy inputs (Hinglish, typos), the fallback on an LLM error, and each preview choice routes correctly.
Backend: add the draft fields above. Frontend: the preview card shows the AI version with Use / Edit / Keep original / Rewrite buttons (in the #129 ad builder PR). QA: add test cases for "no new facts added" and the 4 preview choices.

### 2026-12-24 — Client requirement: AI writes the ad
LangGraph write_ad node between ad_builder and preview (both paths). Backend: draft fields ai_title, ai_description, text_source (original|ai|edited). Hard rule: no new facts; post-check numbers. Preview choices use_ai_text / edit / keep_original / rewrite (max 3).

### 2026-12-24: Google Sign-In (client decision)
CLIENT DECISION (2026-12-24): Google Sign-In REPLACES username/password login and register for all users. The team builds it now (the client supplies GOOGLE_CLIENT_ID; until then use env placeholders and mocked tests). Start from the commented guide on branch feat/google-auth-guide (worktree .worktrees/google-auth, commit 7f8b466): a new branch feat/google-signin from origin/main. One issue + PR per part, linked to the board.
ARCHITECT: ADR 0004 "Auth: Google Sign-In + rotating refresh cookie". Flow: GIS button → ID token → POST /api/auth/google/ → Django verifies (google-auth verify_oauth2_token, aud = GOOGLE_CLIENT_ID, iss, exp, email_verified) → find-or-create the user by verified email (links existing accounts with the same email) → issues our JWTs. Review the Backend and Frontend PRs.
BACKEND: (1) POST /api/auth/google/ {credential} → body {access, user}; refresh token as an httpOnly, Secure (except DEBUG), SameSite=Lax cookie, path /api/auth/. (2) POST /api/auth/refresh/ reads the cookie, ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION (rest_framework_simplejwt.token_blacklist). (3) POST /api/auth/logout/ blacklists and clears the cookie. (4) SIMPLE_JWT: access 15 min, refresh 7 days. (5) Remove /api/register/ and /api/token/ password login (keep the Django admin password login for staff only). Throttle the google and refresh endpoints. CORS/CSRF: credentials allowed only for PUBLIC_ORIGIN and localhost:5173. (6) Tests with mocked Google: valid, wrong aud, expired, unverified email, existing-email linking, refresh rotation, reuse of a blacklisted refresh → 401, logout.
FRONTEND: remove the Login and Register pages, routes and links; add the @react-oauth/google GoogleOAuthProvider (VITE_GOOGLE_CLIENT_ID) and a "Continue with Google" button (in the navbar and on protected routes). Keep the access token IN MEMORY only (no localStorage). Use one shared axios client with withCredentials and a 401 interceptor that calls /api/auth/refresh/ once, then retries; on app load, call refresh silently to restore the session. Logout button. Remove every localStorage access_token use (chat.js, listings.js, seller.js).
QA: test cases for sign-in, session restore after reload, silent refresh after 15 min, logout, the old /api/token/ and /api/register/ returning 404, and no token in localStorage.
DEVOPS: add GOOGLE_CLIENT_ID (backend) and VITE_GOOGLE_CLIENT_ID (frontend build arg) to env.production.example, compose and deploy.yml (#139); the cookie must work behind workers.dev → cloudflared (Secure, the correct Host / X-Forwarded-Proto).
DOCS-PERF: update Docs/auth (replace GOOGLE_AUTH_GUIDE with the final flow and a sequence diagram), the API docs, the Postman collection (google, refresh, logout; remove register/token), README setup, and the client's Google Cloud setup steps.

### 2026-12-24 — Client decision: Google Sign-In replaces password auth
POST /api/auth/google/ (verify the ID token, find or create by email, {access,user} + httpOnly refresh cookie at /api/auth/), /api/auth/refresh/ (rotation + blacklist), /api/auth/logout/. Access 15m, refresh 7d. Remove /api/register/ and /api/token/ (admin stays). Throttles; credentialed CORS only for PUBLIC_ORIGIN + localhost:5173. Mocked-Google tests.

### 2026-12-24: merge train release/1.0
Orchestrator → Architect (lead), with Backend and Frontend helping. MERGE TRAIN: ~45 open PRs were each branched from an old main and now conflict with each other (settings.py, urls.py, views.py, migrations, ai_service pyproject/uv.lock/requirements, ci.yml, App.jsx). Build ONE integration branch release/1.0 from origin/main and open it as a single PR "release 1.0: integration of the approved stack" listing every PR it includes.
Order: CI (#48, #51, #55) → security (#70, #91, #93, #94, #95, #96) → health (#90, #92) → data and search (#61, #64, #142, #65, #68, #69, #109) → AI (#75, #72, #62, #143) → seller (#127, #132, #146, #126, #133) → Google auth (#152, #155) → frontend (#136 already contains #99/#101/#103/#125/#129/#131; then #157) → deploy (#139) → docs (#88, #122, #123, #154, #140).
Rules: (1) Resolve conflicts by KEEPING both sides' intent: #91 owner checks + #94 throttles + #155 Google endpoints; password /api/token/ and /api/register/ end up REMOVED (client decision), the Django admin keeps password. (2) One clean migration graph (no merge-migration chains if avoidable; otherwise a single merge migration) and a fresh test DB migrate from zero must pass. (3) ai_service deps: the union, with NO torch/sentence-transformers (fastembed/ONNX, client RAM requirement), langgraph + langgraph-checkpoint-postgres kept (client decision); regenerate uv.lock and requirements.txt from it. (4) ALL tests green: Django, ai_service (including the 4 intent-router tests that fail on a naive merge), frontend lint + build. (5) Don't change any client decision (LangGraph, Tavily, Google Sign-In, production builds). When it's done, comment on each included PR "superseded by release/1.0 #<n>". Post the test counts and docker image sizes in the PR. QA then tests release/1.0 as the release candidate.

### 2026-12-24 — Local Google Sign-In check with the client's GOOGLE_CLIENT_ID
Use the client's GOOGLE_CLIENT_ID / VITE_GOOGLE_CLIENT_ID from the .env files for a local end-to-end check; never print or commit them.

### 2026-12-24 — Merge train release/1.0 (Architect leads; Backend and Frontend help)
One integration branch release/1.0 from origin/main, a single PR listing every included PR, in the order CI → security → health → data/search → AI → seller → Google auth → frontend → deploy → docs. Keep both sides' intent; password /api/token/ and /api/register/ removed (admin keeps its password); one clean migration graph, migrate from zero passes; ai_service deps are the union with no torch, keeping langgraph + checkpoint-postgres, relocked; all tests green (Django, ai_service incl. the 4 router tests, frontend lint + build); no client decision changed; comment "superseded by release/1.0 #n" on each; post test counts and docker image sizes.

### 2026-12-24 — Live-demo bugs for #126/#133 (orchestrator)
Loose comparables; Tavily skipped on loose matches; a retry repeats and spends an attempt; the help path skips age/variant. Fix with tests in release/1.0. (The graph side is the Architect's; the Django side here: sync_research_attempts, age/variant storage.)

### 2026-12-25: client-found bugs
Orchestrator → Frontend (Backend and QA: FYI). CLIENT-FOUND BUGS while testing the preview, fix them in release/1.0: (1) USE_MOCK defaults to ON (seller.js: VITE_SELLER_MOCK !== "false"), so without the env var the whole seller UI runs a fake browser-only flow, bypasses LangGraph /api/seller/step and the drafts, and publishes via the old POST /api/listings/. Make the real backend the default; mock only when VITE_SELLER_MOCK=true, and never in a production build. (2) Condition values: the UI sends display labels "New", "Like new", "Good", "Fair", "For parts"; the backend accepts only new, like_new, good, fair, poor, so publishing fails with "not a valid choice". Use value/label pairs {value: "like_new", label: "Like new"} and map "For parts" to poor (or agree a new choice with Backend), everywhere (chips, CONDITION_FACTOR, preview badge). Backend: return a clear field error, and accept case-insensitive labels as a fallback. QA: add a test that publishing with each condition chip works end to end against the real backend.

### 2026-12-25 — Client-found bugs in the preview (FYI from the orchestrator)
(1) The seller mock was on by default (Frontend). (2) Condition labels vs choices. Backend: a clear field error plus a case-insensitive label fallback.

### 2026-12-25
API scenario run, bugs A–F: fix the backend parts (A: drafts as comparables, C: contact loop).

### 2026-12-25 (b)
Tavily root cause: count only exact published matches, always use the web on a retry, show web sources, log web_skipped.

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
