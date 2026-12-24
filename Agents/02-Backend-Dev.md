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
