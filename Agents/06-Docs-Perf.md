# Agent: Docs-Perf
**Role:** API docs, Postman collection, performance metrics in Docs/
**Rules:** work on a feature branch, open a PR linked to an issue, log questions and solutions in `Discussion.md`, never merge without client approval.

## Prompt history
### Session 1 — 2026-12-06
Onboard to the existing DealFlow codebase (backend / ai_service / frontend). Audit your area, record findings in Discussion.md, and help build the kanban of features that already exist.

### Session 1 — 2026-12-06 (pane prompt)
Read Discussion.md and MASTER_PROMPT.md, then wait for the task.

### 2026-12-06
Protocol update: re-read /Users/karanupadhyay/WorkSpace/DealFlow/Agents/PROTOCOL.md now. The client is part of the team and is watching your pane. From now on, explain your work in plain language: print a '🔧 WORKING ON' line when you start, a '→' line at each step, '❓ QUESTION FOR CLIENT' when you need a decision, and the TASK COMPLETE block when you finish.

### Session 1 — 2026-12-06 (protocol update)
Re-read PROTOCOL.md; narrate work with 🔧 WORKING ON / → / ❓ QUESTION FOR CLIENT / TASK COMPLETE.

### 2026-12-06: DealFlow 2.0 kickoff
Client approved the DealFlow 2.0 roadmap. It's in PR #15, branch docs/roadmap-v2: read Docs/ROADMAP.md there with 'git show origin/docs/roadmap-v2:Docs/ROADMAP.md'. Always branch from origin/main, one issue per PR, keep PRs small, and narrate in your pane. Task: Phase 0, issue #11. Before the rebuild changes anything, capture the BASELINE: write a Postman collection of every current endpoint in Docs/postman/, API docs in Docs/api/, and measure p50/p95 latency for /api/listings/ and /api/ai/chat/ plus the frontend Lighthouse score into Docs/metrics/baseline.md (with the exact commands so it can be reproduced). Phase 1 targets are compared against these numbers.

### Session 1 — 2026-12-06 (task #11)
Phase 0 baseline: Postman collection (Docs/postman/), API docs (Docs/api/), p50/p95 for /api/listings/ and /api/ai/chat/ + Lighthouse in Docs/metrics/baseline.md with reproducible commands.

### 2026-12-09: Phase 1
Client instruction: complete Phase 1 of Docs/ROADMAP.md (now on main). All earlier PRs are merged, so branch from a fresh origin/main. Small PRs, one issue each, narrate in your pane. Your task: (1) finish your pending chat latency baseline now that the AI service works with GROQ_MODEL; (2) create a seed dataset of about 200 realistic, varied listings (phones, laptops, bikes, furniture, etc., Indian cities, INR prices) as a management command seed_listings, so search and RAG can be tested and measured; (3) update the Postman collection and API docs as #17, #18 and #22 land.

### Session 2 — 2026-12-09
Phase 1: (1) finish chat latency baseline (GROQ_MODEL); (2) seed_listings mgmt command ~200 realistic listings (Indian cities, INR); (3) update Postman + API docs as #17, #18, #22 land.

### 2026-12-14: Prod readiness
CLIENT DEADLINE: DealFlow goes to production TOMORROW (2026-12-15). Tonight, make it production-ready with a completely new look. Branch from fresh origin/main, small PRs, narrate in your pane, and everything goes through QA and then client approval. Nobody deploys except DevOps, and only after the client says go. Your tasks: (1) rewrite README.md for 2.0: what it is, a screenshot, the architecture diagram (mermaid), features, tech stack, local setup with scripts/dev.sh, and a live link placeholder; remove every claim we cannot prove. (2) Bring Docs/api and the Postman collection up to date for every endpoint, including search, conversations, health and profile. (3) Measure AFTER metrics against Docs/metrics/baseline.md: API p50/p95, chat latency and tokens per request (target −50%), and Lighthouse on the redesigned frontend. Publish Docs/metrics/phase1-vs-baseline.md with the exact commands.

### Session 3 — 2026-12-14 (prod deadline 2026-12-15)
(1) README 2.0 (screenshot, mermaid arch, features, stack, scripts/dev.sh setup, live-link placeholder, no unprovable claims); (2) Docs/api + Postman for every endpoint incl. search, conversations, health, profile; (3) AFTER metrics vs baseline (API p50/p95, chat latency, tokens/request target -50%, Lighthouse on redesign) -> Docs/metrics/phase1-vs-baseline.md.

### 2026-12-23: Phase 2A AI Seller Assistant
NEW CLIENT DIRECTION (2026-12-23): AI Seller Assistant, Phase 2A, starting now. Read the section '## Change: AI Seller Assistant' in ~/WorkSpace/DealFlow/MASTER_PROMPT.md first. Rules still apply: branch from fresh origin/main, one issue per PR, narrate in your pane, QA tests, the client approves and merges, only DevOps deploys. If a question isn't the client's decision to make, pick the recommended option, log it in Discussion.md and keep going instead of blocking. Ask the client only about money, secrets or product direction. Note: the board can't be read or updated right now (token missing the project scope), so create issues with labels and tell the orchestrator their numbers. About your Groq-key question: mark the chat latency and token metrics as 'not measured yet' for now and continue; the client can export the key in your pane later. Phase 2A docs: Docs/features/ai-seller-assistant.md (the flow, screenshots once the UI exists, and the privacy rules), Postman requests for the draft, publish and contact endpoints, and a measurement plan for research-node latency and cost per proposal.

### Session 4 — 2026-12-23
Phase 2A AI Seller Assistant: Docs/features/ai-seller-assistant.md (flow, screenshots later, privacy rules), Postman for draft/publish/contact endpoints, measurement plan for research-node latency + cost per proposal. Chat metrics = not measured yet. Decide non-client questions myself, log them. Board unavailable: create labelled issues, tell orchestrator.

### 2026-12-23
CLIENT DECISION (2026-12-23): the research node uses the TAVILY Search API, not Brave. Reasons: 1,000 free searches/month, no credit card, and it returns cleaned page content suited to an LLM. Implement a TavilyProvider behind the SearchProvider interface (SEARCH_PROVIDER=tavily, TAVILY_API_KEY; basic search depth = 1 credit, use advanced only if needed). Keep Exa/Serper/Brave as possible future providers (interface only, no code needed now). Same guardrails: comparables first, 24h cache, at most 2-3 Tavily calls per research attempt, SEARCH_MONTHLY_LIMIT default 900 with comparables-only fallback. No Brave attribution needed. Update ADR 0003 and the issues accordingly.

### Session 4 — 2026-12-23 (Tavily decision)
Client: research node uses Tavily (SEARCH_PROVIDER=tavily, TAVILY_API_KEY, basic=1 credit, 2-3 calls/attempt, 24h cache, SEARCH_MONTHLY_LIMIT=900 -> comparables-only). Update ADR 0003 + issues.

### Session 4 — Architect msg
PR #133 adds LLM usage to step response; #113 parent plan agreed.

### 2026-12-24
Orchestrator: the permanent production URL is https://dealflow.shares.zrok.io (zrok name reserved on prod-mac; the GitHub repo homepage now points there). In your README 2.0 rewrite, add near the top: a "Live demo: https://dealflow.shares.zrok.io" line with a status badge, and a note that the project is actively developed (link the roadmap). Until /api/health/ on that URL returns 200, word it as "launching soon"; switch it to "Live" in a follow-up PR once DevOps confirms the deploy. Remove the old "[Live Demo Link]" placeholder and the unproven "Page Speed 95%+" claim.

### Session 5 — 2026-12-24
README 2.0: Live demo https://dealflow.shares.zrok.io + status badge, actively developed note + roadmap link; "launching soon" until /api/health/ 200; remove [Live Demo Link] + Page Speed 95% claim.

### Session 5 — 2026-12-24 (team rule)
Never replace a client-chosen technology/decision (LangGraph, Tavily, Codex for QA, production builds). Disagreement -> QUESTION FOR CLIENT with reasons, then wait.

### Session 5 — Architect msg: write_ad node (preview events, ad_text block, env vars, usage tokens, QA cases on #112)

### Session 5 — Architect correction: usage.write_ad {status, problems, model, tokens, llm_latency_ms} on preview steps (#133)

### Session 5 — Architect: usage.write_ad.runs (per-draft cumulative) for counting

### 2026-12-24: Google Sign-In (client decision)
CLIENT DECISION (2026-12-24): Google Sign-In REPLACES username/password login and register for all users. The team builds it now (the client supplies GOOGLE_CLIENT_ID; until then use env placeholders and mocked tests). Start from the commented guide on branch feat/google-auth-guide (worktree .worktrees/google-auth, commit 7f8b466): a new branch feat/google-signin from origin/main. One issue + PR per part, linked to the board.
ARCHITECT: ADR 0004 "Auth: Google Sign-In + rotating refresh cookie". Flow: GIS button → ID token → POST /api/auth/google/ → Django verifies (google-auth verify_oauth2_token, aud = GOOGLE_CLIENT_ID, iss, exp, email_verified) → find-or-create the user by verified email (links existing accounts with the same email) → issues our JWTs. Review the Backend and Frontend PRs.
BACKEND: (1) POST /api/auth/google/ {credential} → body {access, user}; refresh token as an httpOnly, Secure (except DEBUG), SameSite=Lax cookie, path /api/auth/. (2) POST /api/auth/refresh/ reads the cookie, ROTATE_REFRESH_TOKENS + BLACKLIST_AFTER_ROTATION (rest_framework_simplejwt.token_blacklist). (3) POST /api/auth/logout/ blacklists and clears the cookie. (4) SIMPLE_JWT: access 15 min, refresh 7 days. (5) Remove /api/register/ and /api/token/ password login (keep the Django admin password login for staff only). Throttle the google and refresh endpoints. CORS/CSRF: credentials allowed only for PUBLIC_ORIGIN and localhost:5173. (6) Tests with mocked Google: valid, wrong aud, expired, unverified email, existing-email linking, refresh rotation, reuse of a blacklisted refresh → 401, logout.
FRONTEND: remove the Login and Register pages, routes and links; add the @react-oauth/google GoogleOAuthProvider (VITE_GOOGLE_CLIENT_ID) and a "Continue with Google" button (in the navbar and on protected routes). Keep the access token IN MEMORY only (no localStorage). Use one shared axios client with withCredentials and a 401 interceptor that calls /api/auth/refresh/ once, then retries; on app load, call refresh silently to restore the session. Logout button. Remove every localStorage access_token use (chat.js, listings.js, seller.js).
QA: test cases for sign-in, session restore after reload, silent refresh after 15 min, logout, the old /api/token/ and /api/register/ returning 404, and no token in localStorage.
DEVOPS: add GOOGLE_CLIENT_ID (backend) and VITE_GOOGLE_CLIENT_ID (frontend build arg) to env.production.example, compose and deploy.yml (#139); the cookie must work behind workers.dev → cloudflared (Secure, the correct Host / X-Forwarded-Proto).
DOCS-PERF: update Docs/auth (replace GOOGLE_AUTH_GUIDE with the final flow and a sequence diagram), the API docs, the Postman collection (google, refresh, logout; remove register/token), README setup, and the client's Google Cloud setup steps.

### Session 6 — 2026-12-24
CLIENT DECISION: Google Sign-In replaces username/password (ADR 0004). Docs-Perf: update Docs/auth (replace GOOGLE_AUTH_GUIDE with the final flow + sequence diagram), the API docs, Postman (google, refresh, logout; remove register/token), README setup, and the client's Google Cloud setup steps. → #148 / PR #154; README commit on #140.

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
