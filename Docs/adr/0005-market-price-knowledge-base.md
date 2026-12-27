# ADR 0005: Market-price knowledge base (`market_price`) and research routing

**Status:** accepted (client requirement 2026-12-27: "no dummy data; real market data in our knowledge base; the agent uses either the web or the knowledge base").
**Kept client choices:** Tavily (search + extract), LangGraph, Groq, fastembed + pgvector. **Not built:** a raw OLX scraper (ToS / anti-bot). Pages are read only through Tavily, and robots/ToS are respected.

## 1. No dummy data
* Delete `listings/management/commands/seed_listings.py`, `backend/full_backup.json`, `backend/listings_backup.json` and every reference from compose/entrypoint/deploy/docs. Prod starts with **zero** listings.
* A CI guard test fails if a `seed_*` command or a `*backup*.json` fixture with Listing rows is back in the repo.
* Tests build their own rows with factories inside the test DB only.

## 2. Table `market_price` (Django app `market`, owned by Backend)
Separate from `Listing`. It is never returned by marketplace search, feed or detail endpoints, and never rendered as an ad.

| column | type | notes |
|---|---|---|
| id | bigserial | |
| category | varchar(40) | same vocabulary as Listing.category (Vehicles, Mobiles, Electronics, Furniture…) |
| brand / model / variant | varchar(80) | normalised lowercase, plus a `display` copy |
| year | smallint null | model/registration year |
| age_months | smallint null | when the page states age instead of year |
| condition | varchar(10) null | new, like_new, good, fair, poor |
| km | int null | vehicles |
| specs | jsonb | storage, ram, screen, fuel… (whitelisted keys only) |
| city / state | varchar(60) null | |
| price | int | INR, 500 ≤ price ≤ 1e8 |
| price_type | varchar(12) | `used_asking` or `new` |
| source_name | varchar(40) | domain, e.g. olx.in |
| source_url | varchar(500) **unique** | canonicalised: no query/fragment, lowercase host |
| title | varchar(160) | page/listing title, phone-scrubbed |
| observed_at | timestamptz | when we read it |
| origin | varchar(12) | `backfill`, `live` (written back by web_research) or `listing` (a published DealFlow sale, optional later) |
| embedding | vector(EMBEDDING_DIMENSIONS) | fastembed, same model and dimension constant as listings, HNSW cosine |

Indexes: `(category, brand, model)`, `(observed_at)`, unique `source_url`, HNSW on embedding.

**No PII:** no seller name, phone, email, photo, exact address or listing-owner id. The writer goes through `clean_market_row()`, a whitelist that scrubs phone/email patterns from title and specs and drops unknown keys. A test asserts that a row containing a phone/email/name field is rejected or scrubbed.

**Dedupe:** upsert on `source_url`. A re-read updates price/observed_at; it never creates a duplicate.
**Retention:** rows older than 365 days are deleted by the same cron. Research uses rows ≤ 30 days only (section 4).

## 3. Ingestion
* `manage.py ingest_market_prices [--category bikes|cars|phones|laptops|tvs|furniture] [--models file] [--refresh] [--max-credits N] [--dry-run]`. `--refresh` = all categories in seed_models.yaml, only models whose newest row is > 21 days old (this is what the weekly scheduler runs); without `--refresh` and `--category` the command exits with an error. It calls the ai_service internal endpoint `POST /internal/market/ingest {category, models[]}`, which reuses `plan_queries → web_research → extract_prices` (no seller, no graph thread) and returns rows. Django validates, embeds and upserts.
* **Backfill seed list:** `backend/src/market/seed_models.yaml` holds the top ~25 models per category (Honda Shine, Activa, Splendor, Swift, iPhone 13…). This is a list of names to search, not price data.
* **Credits:** shared `SEARCH_MONTHLY_LIMIT` counter. Backfill is capped by `--max-credits` (default 300), so live sellers always keep ≥ 600/month. Run log: rows added/updated/dropped, credits, duration.
* **Schedule:** weekly cron (DevOps), which refreshes models whose newest row is > 21 days old, within the credit cap.
* **Flywheel:** every live `web_research` → `extract_prices` result is POSTed by the ai_service (background, best effort) to Django `POST /api/internal/market-prices/` with origin `live`; Django validates through `clean_market_row` and is still the only DB writer (amended 2026-12-27, #191). Outliers are dropped and only verified prices kept (the amount must appear on the page, ADR 0003 §8.3.5).

## 4. Research routing (LangGraph, help path)
New node `kb_lookup` between `agent_research` and `plan_queries`:

```
agent_research ─▶ kb_lookup ──enough──▶ combine ─▶ propose        (path = "kb")
                       └──not enough──▶ plan_queries ─▶ web_research ─▶ extract_prices ─▶ combine (path = "web") ─▶ write-back
```
* Query: `GET /api/internal/market-prices/?category&brand&model&year&km&city` (internal token). Django filters exact `brand+model` (normalised), `observed_at ≥ now-30d`, year ±1 (or age ±12 months), and storage equal when stated. The embedding is used only to rank near-variants, never to widen across models.
* **Enough** = `KB_MIN_MATCHES` (default 5) used_asking rows, from ≥ 2 sources, at least 2 of them in the same city or state. Otherwise go to the web. If the web fails, KB rows are used anyway (research_path `kb`, low confidence).
* **Retry always goes to the web** (attempt ≥ 2 skips kb_lookup), consistent with "never the same result".
* Published DealFlow listings are still added only when published **and** an exact match (unchanged).
* The proposal gains `research_path: "kb" | "web" | "mixed"` (names pinned in ADR 0003 §9.1). Each source is `{url, title, price, kind, source_name, observed_at}`. The UI shows "From our market data" or "Searched the web now", and the source plus date per data point.
* `usage.timings_ms.kb_lookup` is recorded. The KB path target is < 3 s total.

## 5. Ownership
Backend: app/table/migration, `clean_market_row`, internal endpoints, ingestion command, write-back, seed removal, guard test. ai_service (Backend): `/internal/market/ingest`, `kb_lookup` node + routing. DevOps: cron + removing seeding from deploy. Frontend: path badge, per-source date, empty states with no dummy data. QA: no-seed check, KB-hit and web paths for the Honda bike Mumbai example, PII assertions. Docs-Perf: schema, ingestion, freshness, backfill credits, KB-vs-web latency. Architect: this ADR + reviews.
