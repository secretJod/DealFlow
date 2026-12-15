import api from "./client";

export const CATEGORIES = ["Electronics", "Vehicles", "Furniture", "Fashion", "Properties"];
export const CITIES = ["Mumbai", "Delhi", "Bengaluru", "Pune", "Hyderabad", "Chennai", "Kolkata", "Ahmedabad", "Jaipur"];

const authHeaders = () => {
  const token = localStorage.getItem("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
};
const rows = (data) => (Array.isArray(data) ? data : data?.results ?? []);

const matchesFilters = (l, { category, max_price, city }) =>
  (!category || l.category === category) &&
  (max_price === undefined || Number(l.price) <= max_price) &&
  (!city || (l.location || "").toLowerCase().includes(city.toLowerCase()));

const clean = ({ q = "", category = "", max_price = "", city = "" }) => {
  const p = {};
  if (q.trim()) p.q = q.trim();
  if (category) p.category = category;
  if (max_price !== "" && Number(max_price) >= 0) p.max_price = Number(max_price);
  if (city.trim()) p.city = city.trim();
  return p;
};

async function browse(params, signal) {
  const { data } = await api.get("/api/listings/", { signal });
  const terms = (params.q || "").toLowerCase().split(/\s+/).filter(Boolean);
  return rows(data).filter((l) => {
    const text = `${l.title} ${l.description} ${l.category} ${l.location}`.toLowerCase();
    return terms.every((t) => text.includes(t)) && matchesFilters(l, params);
  });
}

/**
 * Search listings. A text query uses the hybrid search API (#18, ranked);
 * no text (or the API not deployed yet → 404) falls back to browsing
 * /api/listings/ with the same filters applied locally.
 */
export async function searchListings(filters, { signal } = {}) {
  const params = clean(filters);
  if (!params.q) return browse(params, signal);
  try {
    const { data } = await api.get("/api/search", {
      params: { q: params.q, category: params.category, max_price: params.max_price, location: params.city, limit: 50 },
      signal,
    });
    return rows(data);
  } catch (err) {
    if (err.response?.status === 404) return browse(params, signal);
    throw err;
  }
}

export async function getListing(id, { signal } = {}) {
  const { data } = await api.get(`/api/listings/${id}/`, { signal });
  return data;
}

/** fields: { title, description, price, category, location, image?: File } */
const toFormData = (fields) => {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") fd.append(k, v);
  });
  return fd;
};

export async function createListing(fields) {
  const { data } = await api.post("/api/listings/", toFormData(fields), { headers: authHeaders() });
  return data;
}

export async function updateListing(id, fields) {
  const { data } = await api.patch(`/api/listings/${id}/`, toFormData(fields), { headers: authHeaders() });
  return data;
}

export async function deleteListing(id) {
  await api.delete(`/api/listings/${id}/`, { headers: authHeaders() });
}

/** The signed-in user's listings: /api/profile/ (#69), falling back to filtering by owner. */
export async function getMyListings(username, { signal } = {}) {
  try {
    const { data } = await api.get("/api/profile/", { headers: authHeaders(), signal });
    return rows(data);
  } catch (err) {
    if (err.response?.status !== 404 || !username) throw err;
    const { data } = await api.get("/api/listings/", { signal });
    return rows(data).filter((l) => l.owner === username);
  }
}

/** Turn a DRF / ADR error response into one readable sentence. */
export function errorMessage(err, fallback = "Something went wrong. Please try again.") {
  const d = err?.response?.data;
  if (!err?.response) return "Can't reach the server. Check your connection and try again.";
  if (typeof d === "string") return fallback;
  if (typeof d?.error === "string") return d.error;
  if (d?.error?.message) return d.error.message;
  if (d?.detail) return d.detail;
  if (d && typeof d === "object") {
    const [field, msgs] = Object.entries(d)[0] || [];
    const msg = Array.isArray(msgs) ? msgs[0] : msgs;
    if (msg) return field && field !== "non_field_errors" ? `${field.replace(/_/g, " ")}: ${msg}` : String(msg);
  }
  return fallback;
}
