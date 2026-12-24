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
