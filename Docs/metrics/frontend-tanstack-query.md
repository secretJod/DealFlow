# TanStack Query: before/after network and latency

> Client decision 2026-12-28: add `@tanstack/react-query` to the frontend (Frontend-Dev's PR, after release/1.0). Issue #216.
> **Before** is measured below. **After** gets filled in from the same script once the PR is up.

## 1. What's measured and how
`Docs/metrics/scripts/frontend_network.cjs` (Playwright, headless Chromium) runs 4 user flows **5 times each, in a fresh browser context each time**. For each flow it records:
- the number of API requests to Django
- the sum of their response times
- the whole flow's duration

The numbers below are medians. Navigation inside a flow is **in-app (SPA)**, as with clicking a link, because a page reload would wipe any in-memory cache.

| Flow | Steps |
|---|---|
| `home_cold` | Open Home |
| `home_detail_back_detail` | Home → listing detail → Back → Forward (the same detail again) |
| `search_filter_back` | Type "bike" (debounced) → click a category chip → click it again (back to the previous params) |
| `refocus` | Open Home, wait 1 s, fire window focus/visibility |

```bash
cd frontend && npm ci && npm run build && npx vite preview --port 4173 --strictPort &
npm i --prefix /tmp/pw playwright
NODE_PATH=/tmp/pw/node_modules NO_CORS=1 node Docs/metrics/scripts/frontend_network.cjs \
  --url http://localhost:4173 --api http://localhost:8000 --runs 5 --out after.json
```
`NO_CORS=1` turns off CORS **in the test browser only**. It's needed when the backend's CORS list doesn't include the preview port; on 2026-12-28 the shared local backend didn't allow :4173. It doesn't change request counts, but CORS preflight requests don't happen. Use the same setting for before and after. `CHROME_PATH` can point at an installed headless Chromium.

## 2. Before (release/1.0 @ 8483ac0, 2026-12-28)
**Environment:** MacBook (Apple silicon), local Django `:8000` (DEBUG) with an **empty listings table**, since dummy data is removed (client decision 2026-12-27). The detail flow uses id 1, which returns 404, so it still exercises fetch and cache. Production build, `vite preview`. Not signed in.

| Flow | API requests | API time (sum) | Flow time | Requests made |
|---|---|---|---|---|
| `home_cold` | 2 | 28 ms | 577 ms | `POST /auth/refresh/`, `GET /listings/` |
| `home_detail_back_detail` | **5** | 44 ms | 1,491 ms | refresh, `GET /listings/`, `GET /listings/1/`, **`GET /listings/` again**, **`GET /listings/1/` again** |
| `search_filter_back` | 3 | 54 ms | 1,272 ms | refresh, `GET /listings/`, `GET /search` (×1–2) |
| `refocus` | 2 | 22 ms | 2,076 ms | refresh, `GET /listings/` (nothing refetched on focus) |

Raw runs: [`data/frontend-network-before.json`](data/frontend-network-before.json).

**Bundle (production build, all JS):** 397.7 kB raw / **132.4 kB gzip**. The entry chunk `index-*.js` is 306.7 kB raw / 100.8 kB gzip.

**Reading it:**
- Going Back and Forward **re-downloads** both the list and the detail. A 30 s `staleTime` should remove those 2 requests (expected after: 3).
- With react-query's default `refetchOnWindowFocus`, `refocus` may go **up** by 1 request once data is older than `staleTime`. That's expected and fine within ~30 s.
- Flow times are dominated by the script's fixed waits and an empty DB, so they're **not** user-perceived latency. Compare before and after on the same machine only.

## 3. After (Frontend's TanStack PR)
_Not measured yet. Same script, same machine, same DB state. Also record the bundle delta (expected: about +13 kB gzip for `@tanstack/react-query`; devtools must **not** be in the production bundle)._

| Flow | API requests before → after | API time before → after |
|---|---|---|
| `home_cold` | 2 → ? | 28 → ? ms |
| `home_detail_back_detail` | 5 → ? (target 3) | 44 → ? ms |
| `search_filter_back` | 3 → ? | 54 → ? ms |
| `refocus` | 2 → ? | 22 → ? ms |
| Bundle gzip | 132.4 kB → ? | |

## 4. Caveats
- An empty inventory means tiny payloads. With real listings, the saved repeat requests are worth more (list payload size × the requests avoided).
- One machine, local backend, 5 runs per flow. This is good for counting requests, not a production latency benchmark.
