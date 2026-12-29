# DealFlow — Master Prompt (owner-editable)

> Edit this file to change the application's direction. The orchestrator re-reads it at the start of every session.

## Product

DealFlow is an AI-powered community marketplace. Users register and log in (JWT), post listings with images, browse and manage them, and chat with an AI assistant that:

- **Buy:** finds matching products from the live inventory (RAG over PostgreSQL) and shows their images in the chat
- **Sell:** estimates the price for items users want to sell
- **Support:** answers platform policy questions (shipping, returns)

## Stack (as built)

- `backend/`: Django REST Framework, PostgreSQL (Neon in prod), SimpleJWT, Cloudinary media
- `ai_service/`: Flask, Groq (`GROQ_MODEL`, default openai/gpt-oss-120b; Llama 3.3 was retired), Semantic Router, RAG with pgvector + cross-encoder re-rank
- `frontend/`: React + Vite + Tailwind, Axios

## Working agreement

- The 6-agent team works through GitHub issues, branches and PRs on `secretJod/DealFlow`.
- The client (repo owner) approves every PR before it is merged. Only DevOps deploys to production.
- Every feature ships with docs in `Docs/`, Postman requests and measured performance metrics.

## Current goals

_(Owner: add the next feature requests here.)_

## Direction: DealFlow 2.0 (set 2026-12-06)

Rebuild DealFlow in phases into an advanced AI marketplace: a vector database, semantic search, real RAG, a price model we train ourselves, evaluation and observability, plus standout features. The Architect drafts `Docs/ROADMAP.md` and the client approves the phases before any build work starts.

## Team setup

- The client takes part directly: every agent explains its work in plain language in its tmux pane (`tmux attach -t dealflow-team`).
- The QA Tester runs on **Codex CLI**. All other agents run on Claude Code.

## Change: AI Seller Assistant (set 2026-12-23), Phase 2A, starts now

When a user arrives as a **seller**, they get two paths:

**A. "List it myself": AI Ad Builder**
- The AI asks for the details **one at a time**: title, category, condition, price, photos, phone number, WhatsApp number, location and any other important details.
- It validates each answer, shows a **preview of the ad card**, and publishes **only after the seller clicks "Publish"**. The AI never publishes on its own.

**Orchestration: LangGraph (client decision).** A StateGraph with interrupt() for every seller decision and a Postgres checkpointer, so a seller can resume.

**B. "Help me sell": Research node → price proposal loop**
1. The seller describes the product.
2. The **Research node** estimates its value from: (a) similar DealFlow listings (pgvector search), (b) **live web results from the Tavily Search API** (client choice, 2026-12-23: 1,000 free searches/month, no card; Google is closed to new users; Brave needs a card). Stay within the free tier: cached, used only when our own comparables are thin, with a hard monthly cap. The provider is swappable via SEARCH_PROVIDER (tavily|exa|serper|brave) for new and used market prices, and (c) our own price model once it exists. The LLM only summarises and explains; it never makes up the number.
3. The AI presents a **well-formatted proposal**: suggested price, a price range, the reasons, and the sources.
4. The seller decides:
   - **Approve** → the loop ends → the AI calls the **Ad Builder** with the price pre-filled → preview → Publish.
   - **Reject** → choose **"Set my own details"** (jump to path A) or **"Retry"** (research again with more detail).
   - **Up to 3 research tries per listing.** After that, only the self-pricing path is offered.

**AI ad writer (both paths, client requirement 2026-12-24):** after the details are collected, in path A or B, the AI rewrites the title and description into a polished ad. It never changes facts (price, specs, age, condition, contact). At the preview the seller can choose: use the AI text, edit it, keep their original, or rewrite (max 3). Publish only on the seller's click.

**Contact privacy (orchestrator default, client can override):** phone and WhatsApp numbers are shown only to logged-in buyers, behind a rate-limited "Show number" click, with a "Chat on WhatsApp" button. The seller ticks a consent box and can hide their number at any time.

<details><summary>Client's original wording (23 Dec)</summary>

#changer - 23 dec
1> when the user came as a seller - he haves two option directly list the product on the site - called the AI tool to create his ad card - ask for details one by one - price photo and important details like phone no. whatsapp no. and more
If ask the Ai to help in selling - AI calls the research node - the user will provide the product details - research node will do the research on the basis of given details that what is the value of this product with the provided information - It give the suggestion - price to sell user - approve(loop end and the Ai - call the ad builder tool which will list the user item on the application) , while if the user rejects - so it should have option to choose the self selling details or retry and research will called again for better results 3 tries a user can do

</details>


## Change: Authentication (set 2026-12-24)
Google Sign-In is the only user login (no username/password register). DealFlow issues its own JWTs: access 15 min (kept in memory), refresh 7 days (httpOnly cookie, rotated and blacklisted), silent refresh, logout. The Django admin keeps its password login for staff.


## Change: Help me sell = web-research agent (set 2026-12-27)
The seller describes the item in one free-text message (e.g. "my bike honda 2 years old some scratch mumbai"). The agent extracts the details, asks only 1-2 price-critical questions (e.g. model, km), runs advanced web searches (Tavily advanced + page extraction) on Indian marketplaces/reviews, extracts real used prices, combines them with published exact-match DealFlow listings, and proposes a price range with reasons tied to the seller's details and clickable sources. The help path always uses web research; a retry uses different queries; max 3 attempts.

## Change: Real market data knowledge base (set 2026-12-27)
- No dummy/seed listings anywhere (dev, preview, prod).
- Knowledge base `market_price` of real public price points (OLX, BikeDekho, CarDekho, Cashify, Quikr…) collected via Tavily search+extract; no personal data; sources and dates kept.
- Seller research: knowledge base first when fresh close matches exist, otherwise live web (Tavily); every web result is saved back to the knowledge base.

## Change: Help me sell = broker-style conversation (set 2026-12-27)
- The AI collects details like a broker, in natural language (any order, Hinglish OK), asks only missing price-relevant follow-ups, handles corrections, and confirms with an editable "Here's what I understood" card before research.

## Change: Buyer deal agent + multi-agent (set 2026-12-27)
- Buyers talk to the AI broker-style; it asks budget and needs, finds and ranks the best real deals (with reasons vs market price), supports refining, never invents listings.
- The assistant is a LangGraph supervisor routing to specialised agents (intake, pricing, research, listing search, deal ranking, ad writing, moderation), each provider-pluggable.
- Google Sign-In to be live in the local preview for client testing.

## Change: TanStack Query (set 2026-12-28)
- Frontend uses TanStack Query for server data (listings, search, drafts, profile) on top of Axios; agent chat flows stay as they are.

## Change: Help me sell collects proper details before pricing (set 2026-12-29)
The seller agent must collect the required details for the item type (e.g. bike: brand, model, year, km, condition, city; car adds fuel and transmission; mobile: model, storage, bill/box) before any price research. "I don't know" gets help identifying the item, never a skip. The seller confirms a summary of the details, then research runs using them. Bikes and cars are never mixed.

## Change: LangSmith tracing for AI agents (set 2026-12-29)
All LangGraph agents are traced in LangSmith (projects dealflow-dev and dealflow-prod) for debugging. The API key lives only in secrets. Tracking issue #234.
