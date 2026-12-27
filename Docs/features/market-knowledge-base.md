# Market price knowledge base (`market_price`)

> **Status:** client requirement 2026-12-27: "remove our dummy listings, get real data … into our knowledge base; the agent uses either the web or the knowledge base." Docs issue #183.
> The design source of truth is [ADR 0005](../adr/0005-market-price-knowledge-base.md) (Architect), with the conversation in ADR 0003 §9. This page summarises it for the team and the client; if they differ, the ADR wins.

## 1. What it is and isn't
- It's a table of **real observed market prices** from public pages, used **only** for price research.
- It is **never** shown as marketplace listings and isn't in `/api/listings/` or search results. It's separate from `Listing`.
- There's **no dummy data anywhere**: the `seed_listings` command, seed fixtures and backups are removed, and production starts with zero fake listings. Empty pages show empty states.

## 2. Schema
| Column | Type | Notes |
|---|---|---|
| `category` | str | bikes, cars, phones, laptops, tvs, furniture … |
| `brand`, `model` | str | normalised (e.g. "Honda", "Shine") |
| `year` / `age_months` | int, null | whatever the page states |
| `condition` | enum, null | new · like_new · good · fair · poor |
| `km` / `storage` / `specs` | int / str / json, null | km for vehicles, storage for phones, other specs as json |
| `city` (+ state) | str, null | |
| `price` | int (INR) | must appear literally in the page text |
| `price_type` | enum | `used_asking` or `new` (new prices are only a depreciation reference) |
| `source_name`, `source_url` | str | `source_url` is **unique** (dedupe key) |
| `observed_at` | datetime | when we read the page; this drives freshness |
| `embedding` | vector (fastembed, pgvector) | for similar-item lookup |

**Never stored:** seller names, phone numbers, emails, profile links, photos, or any other personal data. QA checks this (§5).

## 3. How data gets in
| Path | What happens |
|---|---|
| **Backfill** | `python manage.py ingest_market_prices --category bikes …` runs Tavily search + extract on public pages (OLX, BikeDekho, BikeWale, CarDekho, Cashify, Quikr …). An LLM pulls out structured rows, which are deduped by `source_url` and outlier-filtered. First categories: bikes, cars, phones, laptops, TVs, furniture. |
| **Scheduled** | The same command runs on a cron (DevOps) to refresh rows and delete those older than 365 days. Backfill is capped by `--max-credits` (default **300/month**), so live sellers always keep ≥ 600 of the 900. |
| **Flywheel** | Every live `web_research` result in the seller agent is **also written** to `market_price`, so the knowledge base grows with use and becomes future training data. |

**Rules:**
- Tavily only (a client choice). **No raw OLX scraper.** Respect robots.txt and site ToS.
- Every row keeps its `source_url`, so a price can always be traced back.

## 4. Research routing (in the seller graph)
```mermaid
flowchart LR
  U[understood details] --> KB{"≥ N fresh close matches<br/>in market_price?"}
  KB -- yes --> P1["Proposal: 'From our market data'<br/>sources + dates"]
  KB -- no --> W[web_research via Tavily] --> S[(write rows to market_price)] --> P2["Proposal: 'Searched the web now'<br/>sources + dates"]
  L[own listings: published AND exact match only] -.-> P1 & P2
```
- **Close match:** exact brand + model (normalised), year ±1 (or age ±12 months), and the same storage when stated. The embedding only ranks near-variants and never widens the search to other models.
- **Enough:** `KB_MIN_MATCHES` (default **5**) used_asking rows, from ≥ 2 sources, with at least 2 in the same city or state.
- **Fresh:** `observed_at` ≤ **30 days** ago for research. Rows are **kept 365 days**, then deleted by the cron.
- **Retry always uses the web** (attempt ≥ 2 skips `kb_lookup`). If the web fails and KB rows exist, the result is `kb` with `confidence: low` and a `missing` entry.
- The proposal has `research_path: kb | web | mixed` (`mixed` = KB rows plus this turn's web results; ADR 0003 §9.1). Each source is `{url, title, price, kind, source_name, observed_at}`, with `kind` one of `market_used | market_new | listing | web_used | web_new`.
- The proposal says **which path** was used. Every data point shows its **source link and date**.

## 5. Checks (for QA)
- [ ] No seed data anywhere: no `seed_*` users, no fixtures or backups in the repo, an empty prod DB on first start, and no deploy step that seeds.
- [ ] The Honda Shine, Mumbai example **twice**. The first run, with an empty KB, shows "Searched the web now" and writes rows. The second, with ≥ N fresh rows, shows "From our market data" and spends 0 Tavily credits.
- [ ] Rows older than 30 days → the web path is used again.
- [ ] No PII in `market_price`. A grep over the table finds no phone, email or name patterns.
- [ ] `market_price` rows never appear in listings, search, or chat product results.

## 6. Cost and speed
Measured in the [measurement plan §9](../metrics/seller-assistant-plan.md#9-knowledge-base-vs-web-and-backfill-credits): the Tavily credits used by the backfill, and proposal latency through the KB path versus the web path.
