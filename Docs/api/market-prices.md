# Internal market-price API (ADR 0005, #188)

Internal bearer token only (`Authorization: Bearer $INTERNAL_API_TOKEN`). These endpoints are never public, and rows are never shown as marketplace listings.

## GET /api/internal/market-prices/
Query: `brand`, `model` (both required), optional `category`, `year`, `age_months`, `storage`, `city`.
Returns fresh (≤ 30 days old) **exact** brand+model rows. The year matches ±1 (or age ±12 months), and storage must be equal when given. Same-city rows come first.
```json
{"count": 2, "rows": [{"url": "https://olx.in/item/…", "title": "Honda Shine 2023", "price": 58000,
  "price_type": "used_asking", "source_name": "olx.in", "observed_at": "2026-12-27",
  "city": "Mumbai", "state": null, "year": 2023, "age_months": null, "km": 12000,
  "condition": "good", "specs": {}, "origin": "live"}]}
```

## POST /api/internal/market-prices/
Body: `{"rows": [...≤200], "origin": "live" | "backfill"}` → `{"added", "updated", "dropped"}`.
Every row goes through `clean_market_row`:
- unknown keys (seller name, phone, email, photo, owner) are dropped;
- phone numbers and emails are scrubbed from the title and specs;
- the price must be between ₹500 and ₹10 crore;
- `source_url` is canonicalised (https, lowercase host, no `www.`, no query or fragment) and upserted, so the same page is never stored twice.

## Ingestion
```
python manage.py ingest_market_prices --category bikes [--models file.yaml] [--max-credits 300] [--dry-run]
python manage.py ingest_market_prices --refresh --max-credits 300     # weekly cron (DevOps)
```
- Each model in `backend/src/market/seed_models.yaml` (a list of names to search, not prices) is sent to the AI service `POST /internal/market/ingest`, which uses Tavily search+extract. No raw scraping.
- The run stops at `--max-credits`, or when the monthly search budget is exhausted.
- `--refresh` skips models that have a row newer than 21 days.
- Rows older than 365 days are purged at the end of every run.
