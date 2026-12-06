import api from "./client";

export const CATEGORIES = ["Electronics", "Fashion", "Furniture", "Properties", "Vehicles"];

// Until the backend search API (#18) ships, default to a client-side mock.
// Set VITE_USE_SEARCH_MOCK=false to call GET /api/search for real.
const USE_MOCK = import.meta.env.VITE_USE_SEARCH_MOCK !== "false";

const clean = ({ q = "", category = "", max_price = "" }) => {
  const params = {};
  if (q.trim()) params.q = q.trim();
  if (category) params.category = category;
  if (max_price !== "" && !Number.isNaN(Number(max_price))) params.max_price = Number(max_price);
  return params;
};

async function mockSearch(params, signal) {
  const { data } = await api.get("/api/listings/", { signal });
  const terms = (params.q || "").toLowerCase().split(/\s+/).filter(Boolean);
  return data.filter((l) => {
    const text = `${l.title} ${l.description} ${l.category} ${l.location}`.toLowerCase();
    return (
      terms.every((t) => text.includes(t)) &&
      (!params.category || l.category === params.category) &&
      (params.max_price === undefined || Number(l.price) <= params.max_price)
    );
  });
}

/** Search listings. Returns an array of listings (same shape as /api/listings/). */
export async function searchListings(filters, { signal } = {}) {
  const params = clean(filters);
  if (USE_MOCK) return mockSearch(params, signal);
  const { data } = await api.get("/api/search", { params, signal });
  return Array.isArray(data) ? data : data.results ?? [];
}
