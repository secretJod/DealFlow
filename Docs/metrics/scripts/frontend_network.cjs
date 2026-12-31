// Frontend network + latency flows: before/after TanStack Query (issue: see Docs/metrics/frontend-tanstack-query.md).
// Counts API requests the browser makes per user flow, and how long the flow waits on them.
// Usage: node Docs/metrics/scripts/frontend_network.cjs --url http://localhost:4173 --api http://localhost:8000 --runs 5 --out result.json
// Needs: npm i playwright (any recent version) and a production build served with `vite preview`.
const { chromium } = require("playwright");

const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const URL_ = arg("url", "http://localhost:4173");
const API = arg("api", "http://localhost:8000");
const RUNS = Number(arg("runs", "5"));
const OUT = arg("out", "");
const DETAIL_ID = arg("detail-id", "1");

const FLOWS = {
  // 1. Cold load of Home (listings/search on first paint).
  home_cold: async (p) => { await p.goto(URL_ + "/"); await p.waitForLoadState("networkidle"); },
  // 2. Home → detail → back to Home → same detail again, with in-app (SPA) navigation, not page reloads. A cache should avoid the repeat fetches.
  home_detail_back_detail: async (p) => {
    await p.goto(URL_ + "/"); await p.waitForLoadState("networkidle");
    const spa = (path) => p.evaluate((u) => { history.pushState({}, "", u); dispatchEvent(new PopStateEvent("popstate")); }, path);
    await spa(`/listings/${DETAIL_ID}`); await p.waitForTimeout(300); await p.waitForLoadState("networkidle");
    await p.evaluate(() => history.back()); await p.waitForTimeout(300); await p.waitForLoadState("networkidle");
    await p.evaluate(() => history.forward()); await p.waitForTimeout(300); await p.waitForLoadState("networkidle");
  },
  // 3. Type a search (debounced), then change a category chip, then clear it again (the same params as before).
  search_filter_back: async (p) => {
    await p.goto(URL_ + "/"); await p.waitForLoadState("networkidle");
    const box = p.locator('input[placeholder*="sofa"]').first();
    await box.fill("bike"); await p.waitForTimeout(600); await p.waitForLoadState("networkidle");
    const chip = p.locator('[aria-label="Categories"] button').nth(1);
    if (await chip.count()) { await chip.click(); await p.waitForLoadState("networkidle"); await chip.click(); await p.waitForLoadState("networkidle"); }
  },
  // 4. Window refocus after 1 s (react-query refetches stale queries on focus; the old code doesn't).
  refocus: async (p) => {
    await p.goto(URL_ + "/"); await p.waitForLoadState("networkidle"); await p.waitForTimeout(1000);
    await p.evaluate(() => { window.dispatchEvent(new Event("visibilitychange")); window.dispatchEvent(new Event("focus")); });
    await p.waitForTimeout(500); await p.waitForLoadState("networkidle");
  },
};

(async () => {
  // NO_CORS=1: only for a local preview on a port the backend's CORS list doesn't allow. Counts stay valid, but there are no preflights.
  const browser = await chromium.launch({
    ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}),
    ...(process.env.NO_CORS ? { args: ["--disable-web-security"] } : {}),
  });
  const results = {};
  for (const [name, flow] of Object.entries(FLOWS)) {
    results[name] = [];
    for (let r = 0; r < RUNS; r++) {
      const ctx = await browser.newContext();
      const page = await ctx.newPage();
      const reqs = [];
      page.on("requestfailed", (req) => { if (req.url().startsWith(API)) reqs.push({ m: req.method(), u: req.url().slice(API.length).split("?")[0], ms: -1, failed: true }); });
      page.on("requestfinished", async (req) => {
        if (!req.url().startsWith(API) || req.method() === "OPTIONS") return;
        const t = req.timing();
        reqs.push({ m: req.method(), u: req.url().slice(API.length).split("?")[0], ms: Math.round(t.responseEnd) });
      });
      const t0 = Date.now();
      await flow(page);
      const total = Date.now() - t0;
      results[name].push({ total_ms: total, api_requests: reqs.length, api_ms_sum: reqs.reduce((a, b) => a + Math.max(b.ms, 0), 0), reqs });
      await ctx.close();
    }
  }
  await browser.close();
  const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
  const summary = Object.fromEntries(Object.entries(results).map(([k, v]) => [k, {
    api_requests_median: med(v.map((x) => x.api_requests)),
    api_ms_sum_median: med(v.map((x) => x.api_ms_sum)),
    flow_ms_median: med(v.map((x) => x.total_ms)),
    endpoints: v[0].reqs.map((x) => `${x.m} ${x.u}`),
  }]));
  console.log(JSON.stringify(summary, null, 2));
  if (OUT) require("fs").writeFileSync(OUT, JSON.stringify({ url: URL_, runs: RUNS, summary, results }, null, 2));
})();
