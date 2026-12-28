# Frontend data fetching (TanStack Query)

> Client decision 2026-12-28. Implemented by Frontend-Dev (PR pending). This note describes the agreed rules, and gets updated with file names when the PR lands. Measurements: [TanStack before/after](../metrics/frontend-tanstack-query.md). Issue #216.

## Layers
| Layer | Role |
|---|---|
| `src/api/*` (Axios) | **Still the fetch layer.** One shared client (`client.js`) with `withCredentials`, plus the Google Sign-In 401 → refresh-once → retry interceptor |
| TanStack Query | Caching, deduplication, loading/error state, invalidation. `QueryClientProvider` in `main.jsx` |
| LangGraph chat flows | **Not** in react-query. The seller (`/api/seller/step`) and buyer (`/api/buyer/step`) step flows stay as they are: they're stateful conversations, not cacheable reads |

## Query keys (one factory)
| Key | Data |
|---|---|
| `listings` | the listings list |
| `listing(id)` | one listing |
| `search(params)` | search + filters. Uses `placeholderData` (keep previous) for pagination, so results don't flash empty |
| `drafts` | my drafts |
| `me` | profile / current user |

## Defaults
- `staleTime` about **30 s** for listings. Back/forward within that window doesn't refetch.
- **No retry on 401/403/404.** Auth is handled once by the Axios interceptor (refresh then retry), so react-query mustn't retry it again.
- Mutations (publish, edit, delete) **invalidate** the matching keys: `listings`, `listing(id)`, `search`, `drafts`.
- Devtools are only in dev builds, never in the production bundle.

## Checks
- Vitest and Playwright stay green. QA re-runs the listings/search/publish regression.
- The bundle size delta is reported in the PR and in the measurement doc.
