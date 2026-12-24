import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { searchListings, CATEGORIES, CITIES, errorMessage } from "../api/listings";
import ListingCard, { ListingCardSkeleton } from "../components/ListingCard";
import { Button, EmptyState, Icon, Input, Select } from "../components/ui";
import { cn } from "../lib/cn";

const CATEGORY_ICONS = { Electronics: "sparkles", Vehicles: "arrowRight", Furniture: "image", Fashion: "tag", Properties: "pin" };
const PRICE_STEPS = [["", "Any price"], ["1000", "Under ₹1,000"], ["5000", "Under ₹5,000"], ["20000", "Under ₹20,000"], ["50000", "Under ₹50,000"], ["100000", "Under ₹1,00,000"]];

function Home() {
  const [params, setParams] = useSearchParams();
  const filters = {
    q: params.get("q") || "",
    category: params.get("category") || "",
    max_price: params.get("max_price") || "",
    city: params.get("city") || "",
  };
  const filterKey = JSON.stringify(filters);
  const [query, setQuery] = useState(filters.q);
  const [state, setState] = useState({ status: "loading", items: [], error: "" });
  const [reloadKey, setReloadKey] = useState(0);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const resultsRef = useRef(null);

  const update = (patch) => {
    const next = { ...filters, ...patch };
    const clean = Object.fromEntries(Object.entries(next).filter(([, v]) => v !== ""));
    setParams(clean, { replace: true });
  };

  // Debounce typing into the URL.
  useEffect(() => {
    if (query === filters.q) return;
    const t = setTimeout(() => update({ q: query }), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);

  useEffect(() => {
    const controller = new AbortController();
    const f = JSON.parse(filterKey);
    searchListings(f, { signal: controller.signal })
      .then((items) => setState({ status: "ready", items, error: "" }))
      .catch((err) => {
        if (err.name === "CanceledError") return;
        setState({ status: "error", items: [], error: errorMessage(err, "We couldn't load listings.") });
      });
    return () => controller.abort();
  }, [filterKey, reloadKey]);

  const isFiltered = Object.values(filters).some(Boolean);
  const activeCount = [filters.category, filters.max_price, filters.city].filter(Boolean).length;
  const loading = state.status === "loading";

  const submitHero = (e) => {
    e.preventDefault();
    update({ q: query });
    resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-border bg-gradient-to-b from-brand-50 to-bg dark:from-brand-900/30 dark:to-bg">
        <div className="mx-auto max-w-7xl px-4 pb-10 pt-12 sm:px-6 sm:pt-16 lg:px-8">
          <div className="max-w-2xl">
            <p className="inline-flex items-center gap-1.5 rounded-full bg-surface px-3 py-1 text-xs font-semibold text-brand-700 shadow-card dark:text-brand-300">
              <Icon name="sparkles" size={14} /> AI-powered local marketplace
            </p>
            <h1 className="mt-4 text-4xl font-extrabold tracking-tight text-fg sm:text-5xl">
              Find great deals <span className="text-brand-600 dark:text-brand-400">near you</span>
            </h1>
            <p className="mt-3 text-lg text-muted">Buy and sell anything locally, from phones to sofas to flats.</p>
          </div>

          <form role="search" onSubmit={submitHero} className="mt-8 flex max-w-2xl gap-2 rounded-2xl border border-border bg-surface p-2 shadow-raised">
            <label htmlFor="hero-search" className="sr-only">Search listings</label>
            <div className="relative flex-1">
              <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
              <input
                id="hero-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Try “road bike under 15k” or “sofa”"
                className="h-12 w-full rounded-xl bg-transparent pl-10 pr-3 text-base text-fg placeholder:text-muted/80 focus:outline-none"
              />
            </div>
            <Button type="submit" size="lg" className="shrink-0">Search</Button>
          </form>

          <div className="mt-6 flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]" role="group" aria-label="Categories">
            <CategoryChip active={!filters.category} onClick={() => update({ category: "" })} icon="tag">All</CategoryChip>
            {CATEGORIES.map((c) => (
              <CategoryChip key={c} active={filters.category === c} onClick={() => update({ category: filters.category === c ? "" : c })} icon={CATEGORY_ICONS[c]}>
                {c}
              </CategoryChip>
            ))}
          </div>
        </div>
      </section>

      {/* Results */}
      <section ref={resultsRef} className="mx-auto max-w-7xl scroll-mt-20 px-4 py-8 sm:px-6 lg:px-8" aria-labelledby="results-heading">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="results-heading" className="text-2xl font-bold text-fg">
              {filters.q ? <>Results for “{filters.q}”</> : filters.category ? filters.category : "Fresh recommendations"}
            </h2>
            <p className="mt-1 text-sm text-muted" aria-live="polite">
              {loading ? "Loading listings…" : state.status === "ready" ? `${state.items.length} listing${state.items.length === 1 ? "" : "s"}` : ""}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {isFiltered && (
              <Button variant="ghost" size="sm" onClick={() => { setQuery(""); setParams({}, { replace: true }); }}>
                Clear all
              </Button>
            )}
            <Button variant="secondary" size="sm" className="lg:hidden" aria-expanded={filtersOpen} aria-controls="filters" onClick={() => setFiltersOpen((o) => !o)}>
              <Icon name="filter" size={16} /> Filters{activeCount ? ` (${activeCount})` : ""}
            </Button>
          </div>
        </div>

        <div className="mt-6 grid gap-6 lg:grid-cols-[15rem_1fr]">
          <aside id="filters" aria-label="Filters" className={cn("space-y-4 lg:block", filtersOpen ? "block" : "hidden")}>
            <div className="space-y-4 rounded-xl border border-border bg-surface p-4 lg:sticky lg:top-20">
              <Select label="Category" value={filters.category} onChange={(e) => update({ category: e.target.value })}>
                <option value="">All categories</option>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Select label="Max price" value={filters.max_price} onChange={(e) => update({ max_price: e.target.value })}>
                {PRICE_STEPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
              <Input
                label="City"
                list="city-options"
                placeholder="Any city"
                defaultValue={filters.city}
                key={filters.city}
                leading={<Icon name="pin" size={16} />}
                onBlur={(e) => e.target.value !== filters.city && update({ city: e.target.value })}
                onKeyDown={(e) => e.key === "Enter" && update({ city: e.currentTarget.value })}
              />
              <datalist id="city-options">{CITIES.map((c) => <option key={c} value={c} />)}</datalist>
            </div>
          </aside>

          <div>
            {loading && (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
                {Array.from({ length: 6 }, (_, i) => <ListingCardSkeleton key={i} />)}
              </div>
            )}
            {state.status === "error" && (
              <EmptyState
                tone="danger"
                icon="alert"
                title="Something went wrong"
                description={state.error}
                action={<Button onClick={() => { setState((s) => ({ ...s, status: "loading" })); setReloadKey((k) => k + 1); }}>Try again</Button>}
              />
            )}
            {state.status === "ready" && state.items.length === 0 && (
              <EmptyState
                title={isFiltered ? "No listings match your search" : "No listings yet"}
                description={isFiltered ? "Try a different word, or remove a filter." : "Be the first to post something for sale."}
                action={isFiltered ? (
                  <Button variant="secondary" onClick={() => { setQuery(""); setParams({}, { replace: true }); }}>Clear filters</Button>
                ) : (
                  <Button to="/sell"><Icon name="plus" size={16} /> Post a listing</Button>
                )}
              />
            )}
            {state.status === "ready" && state.items.length > 0 && (
              <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {state.items.map((l, i) => (
                  <li key={l.id}><ListingCard listing={l} priority={i < 3} /></li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>
    </>
  );
}

function CategoryChip({ active, onClick, icon, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-4 py-2 text-sm font-medium transition-colors",
        active ? "border-brand-600 bg-brand-600 text-white" : "border-border bg-surface text-fg hover:border-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30",
      )}
    >
      <Icon name={icon} size={16} />
      {children}
    </button>
  );
}

export default Home;
