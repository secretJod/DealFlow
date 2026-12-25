# Lighthouse: redesign (2026-12-15)

Lighthouse 12.2.1, default **mobile** preset (simulated slow 4G, 4× CPU slowdown), production build (`vite build` + `vite preview`), sample API on :8000.

| Page | Performance | Accessibility | Best practices | SEO | LCP | CLS | TBT |
|---|---|---|---|---|---|---|---|
| `/` | 99 | 100 | 100 | 92 | 2.2 s | 0 | 0 ms |
| `/listings/1` | 99 | 100 | 100 | 92 | 2.1 s | 0 | 0 ms |
| `/login` | 99 | 100 | 100 | 91 | 1.8 s | 0 | 0 ms |

Before the CLS fix (footer jumping below the lazy-route loader) Home scored performance 74 with CLS 0.343.
