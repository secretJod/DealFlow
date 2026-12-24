import api from "./client";
import { createListing } from "./listings";

/*
 * Seller Assistant API (Phase 2A). PROPOSED CONTRACT — mocked in the browser
 * until the backend/AI PRs land. Set VITE_SELLER_MOCK=false to use the real API.
 *
 *   POST  /api/listings/drafts/ · PATCH /api/listings/drafts/<id>/   (contact numbers: form field → draft only)
 *   POST  /api/listings/drafts/<id>/research-attempts/  → AI Estimate (ADR 0003), 429 after 3
 *   POST  /api/listings/drafts/<id>/publish/            only on the seller's Publish click
 *   GET   /api/listings/<id>/contact/  (JWT, throttled, consent)    → { phone, whatsapp }
 *
 * Proposal = {
 *   suggested_price: number, low: number, high: number, currency: "INR",
 *   confidence: "low"|"medium"|"high",
 *   reasons: string[],
 *   sources: [{ title, url, price?, kind: "dealflow"|"web"|"model" }],
 *   attempt: 1..3, attempts_left: 0..2
 * }
 * Errors: 429 { error: { code: "research_limit", … } } once 3 attempts are used.
 */
export const MAX_RESEARCH_ATTEMPTS = 3;
export const CONDITIONS = ["New", "Like new", "Good", "Fair", "For parts"];
const USE_MOCK = import.meta.env.VITE_SELLER_MOCK !== "false";

const authHeaders = () => {
  const t = localStorage.getItem("access_token");
  return t ? { Authorization: `Bearer ${t}` } : {};
};

// ── Mock research node ────────────────────────────────────────────────────
const BASE_PRICES = { Electronics: 18000, Vehicles: 45000, Furniture: 9000, Fashion: 1500, Properties: 2500000 };
const CONDITION_FACTOR = { New: 0.9, "Like new": 0.78, Good: 0.62, Fair: 0.45, "For parts": 0.2 };
const round = (n) => (n >= 100000 ? Math.round(n / 1000) * 1000 : Math.round(n / 100) * 100);

async function mockResearch(draft, attempt) {
  await new Promise((r) => setTimeout(r, 1400));
  if (attempt > MAX_RESEARCH_ATTEMPTS) {
    const err = new Error("limit");
    err.response = { status: 429, data: { error: { code: "research_limit", message: "You've used all 3 price checks for this listing. Please set your own price." } } };
    throw err;
  }
  const base = BASE_PRICES[draft.category] ?? 10000;
  const factor = CONDITION_FACTOR[draft.condition] ?? 0.6;
  const jitter = 1 + (attempt - 2) * 0.04; // later attempts refine slightly
  const mid = round(base * factor * jitter);
  const q = encodeURIComponent(`${draft.title} price used`);
  return {
    suggested_price: mid,
    low: round(mid * 0.85),
    high: round(mid * 1.15),
    currency: "INR",
    confidence: attempt === 1 ? "medium" : "high",
    reasons: [
      `Similar ${draft.category?.toLowerCase() || "items"} on DealFlow sold between ${round(mid * 0.8).toLocaleString("en-IN")} and ${round(mid * 1.2).toLocaleString("en-IN")}.`,
      `"${draft.condition || "Used"}" condition typically sells at about ${Math.round(factor * 100)}% of the new price.`,
      draft.location ? `Demand in ${draft.location} is in line with the national average.` : "Pricing in the middle of the range usually sells within 2 weeks.",
    ],
    sources: [
      { title: `3 similar listings on DealFlow`, url: `/?q=${encodeURIComponent(draft.title || "")}`, kind: "dealflow" },
      { title: `Web results: ${draft.title || "this item"}`, url: `https://www.google.com/search?q=${q}`, kind: "web" /* mock only; real sources come from Tavily via the research node */ },
    ],
    attempt,
    attempts_left: MAX_RESEARCH_ATTEMPTS - attempt,
    _mock: true,
  };
}

// ── Real API: Backend draft flow (ADR 0003, #108) ─────────────────────────
const KIND_MAP = { listing: "dealflow", web_used: "web", web_new: "web" };
const draftFields = (d) => ({
  title: d.title, category: d.category, condition: d.condition, description: d.description,
  location: d.location, ...(d.price ? { price: d.price } : {}),
});

/** Map the ADR 0003 AI Estimate onto the card's shape. confidence "none" → suggested_price null. */
export function normalizeEstimate(e, attempt) {
  return {
    suggested_price: e.suggested ?? null, low: e.low ?? null, high: e.high ?? null, currency: e.currency || "INR",
    confidence: e.confidence || "low",
    reasons: Array.isArray(e.reasons) ? e.reasons : e.proposal ? [e.proposal] : [],
    missing: e.missing || [],
    sources: (e.sources || []).map((s) => ({
      title: s.title, price: s.price, kind: KIND_MAP[s.kind] || s.kind,
      url: String(s.source || "").startsWith("listing:") ? `/listings/${s.source.slice(8)}` : s.source,
    })),
    attempt, attempts_left: e.attempts_left ?? MAX_RESEARCH_ATTEMPTS - attempt,
  };
}

/** Create or update the server-side draft; returns its id. Contact numbers go here (form field), never to the AI. */
export async function saveDraft(draft) {
  const body = draftFields(draft);
  if (draft.id) { await api.patch(`/api/listings/drafts/${draft.id}/`, body, { headers: authHeaders() }); return draft.id; }
  const { data } = await api.post("/api/listings/drafts/", body, { headers: authHeaders() });
  return data.id;
}

/** Ask the research node for a price proposal. `attempt` is 1-based; the server caps at 3 (429). */
export async function researchPrice(draft, attempt, { extraDetails } = {}) {
  if (USE_MOCK) return mockResearch(draft, attempt);
  const id = await saveDraft(draft);
  const { data } = await api.post(`/api/listings/drafts/${id}/research-attempts/`, { extra_details: extraDetails || undefined }, { headers: authHeaders() });
  return { ...normalizeEstimate(data, attempt), draft_id: id };
}

/**
 * Publish a listing from the assistant. Only called after the seller clicks Publish.
 * Contact fields are sent only with consent; the backend ignores unknown fields until it supports them.
 */
export async function publishListing(draft) {
  const consent = Boolean(draft.contact_consent);
  if (!USE_MOCK) {
    const id = await saveDraft(draft);
    const form = new FormData();
    if (draft.image) form.append("image", draft.image);
    form.append("contact_consent", consent ? "true" : "false");
    if (consent && draft.phone) form.append("phone", draft.phone);
    if (consent && draft.whatsapp) form.append("whatsapp", draft.whatsapp);
    await api.patch(`/api/listings/drafts/${id}/`, form, { headers: authHeaders() });
    const { data } = await api.post(`/api/listings/drafts/${id}/publish/`, {}, { headers: authHeaders() });
    return data;
  }
  return createListing({
    title: draft.title.trim(),
    category: draft.category,
    description: [draft.description?.trim(), draft.condition ? `Condition: ${draft.condition}` : ""].filter(Boolean).join("\n\n"),
    price: draft.price,
    location: draft.location?.trim(),
    condition: draft.condition,
    image: draft.image || undefined,
    contact_consent: consent ? "true" : "false",
    phone: consent ? draft.phone : undefined,
    whatsapp: consent ? draft.whatsapp : undefined,
  });
}

// ── Contact reveal (Listing Detail) ───────────────────────────────────────
/** Whether a listing exposes a phone / WhatsApp (seller consented). Missing flags → hidden. */
export const contactFlags = (listing) => ({
  phone: Boolean(listing?.has_phone ?? (USE_MOCK && listing?.contact_consent)),
  whatsapp: Boolean(listing?.has_whatsapp ?? (USE_MOCK && listing?.contact_consent)),
});

export async function revealContact(listingId) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 500));
    return { phone: "+919876543210", whatsapp: "+919876543210", whatsapp_url: "https://wa.me/919876543210", _mock: true };
  }
  const { data } = await api.get(`/api/listings/${listingId}/contact/`, { headers: authHeaders() });
  return data;
}

// ── Validation shared by the form and the chat builder ────────────────────
/** Indian mobile: 10 digits starting 6–9, optional +91 / 0 prefix. Returns E.164 or null. */
export function normalizePhone(input) {
  const digits = String(input || "").replace(/[^\d]/g, "").replace(/^(91|0)(?=\d{10}$)/, "");
  return /^[6-9]\d{9}$/.test(digits) ? `+91${digits}` : null;
}

export const formatPhone = (e164) => (e164 ? `${e164.slice(0, 3)} ${e164.slice(3, 8)} ${e164.slice(8)}` : "");
