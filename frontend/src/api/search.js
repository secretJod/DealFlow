import api from "./client";

export const CATEGORIES = ["Electronics", "Fashion", "Furniture", "Properties", "Vehicles"];

// GET /api/search caps results at 50 (#18).
const SEARCH_LIMIT = 50;

const clean = ({ q = "", category = "", max_price = "" }) => {
  const params = {};
  if (q.trim()) params.q = q.trim();
  if (category) params.category = category;
  if (max_price !== "" && Number(max_price) >= 0) params.max_price = Number(max_price);
  return params;
};

// No text query: browse all listings and apply the structured filters locally.
// (/api/search requires `q`, so filter-only browsing stays on /api/listings/.)
async function browse(params, signal) {
  const { data } = await api.get("/api/listings/", { signal });
  const rows = Array.isArray(data) ? data : data.results ?? [];
  return rows.filter(
    (l) =>
      (!params.category || l.category === params.category) &&
      (params.max_price === undefined || Number(l.price) <= params.max_price),
  );
}

/**
 * Search listings. With a text query → hybrid search API (ranked best-first);
 * without → browse with filters. Returns an array of listings.
 */
export async function searchListings(filters, { signal } = {}) {
  const params = clean(filters);
  if (!params.q) return browse(params, signal);
  const { data } = await api.get("/api/search", {
    params: { ...params, limit: SEARCH_LIMIT },
    signal,
  });
  return Array.isArray(data) ? data : data.results ?? [];
}
