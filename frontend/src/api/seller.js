import api from "./client";
import { createListing } from "./listings";
import { queryClient } from "../lib/queryClient";

/** A publish changes the listings lists and "my listings" (TanStack Query caches). */
const published = (data) => { queryClient.invalidateQueries({ queryKey: ["listings"] }); queryClient.invalidateQueries({ queryKey: ["me"] }); return data; };

/*
 * Seller Assistant API (Phase 2A). PROPOSED CONTRACT — mocked in the browser
 * for local UI work only: set VITE_SELLER_MOCK=true in dev. The real backend is the default,
 * and production builds never use the mock.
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
// Backend choices (Listing.condition): value = what the API accepts, label = what the seller sees.
export const CONDITIONS = [
  { value: "new", label: "New" },
  { value: "like_new", label: "Like new" },
  { value: "good", label: "Good" },
  { value: "fair", label: "Fair" },
  { value: "poor", label: "For parts" },
];
const BY_VALUE = Object.fromEntries(CONDITIONS.map((c) => [c.value, c.label]));
/** "like_new" → "Like new" (unknown values pass through). */
export const conditionLabel = (v) => BY_VALUE[v] || v || "";
/** "Like new" / "like_new" / "LIKE NEW" → "like_new"; anything else → "". */
export const toConditionValue = (v) => {
  const s = String(v || "").trim().toLowerCase();
  return CONDITIONS.find((c) => c.value === s || c.label.toLowerCase() === s)?.value || "";
};
// Mock only when asked for, and never in a production build.
const USE_MOCK = !import.meta.env.PROD && import.meta.env.VITE_SELLER_MOCK === "true";
export const SELLER_MOCK = USE_MOCK;

// ── Mock research node ────────────────────────────────────────────────────
const BASE_PRICES = { Electronics: 18000, Vehicles: 45000, Furniture: 9000, Fashion: 1500, Properties: 2500000 };
const CONDITION_FACTOR = { new: 0.9, like_new: 0.78, good: 0.62, fair: 0.45, poor: 0.2 };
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
      `"${conditionLabel(draft.condition) || "Used"}" condition typically sells at about ${Math.round(factor * 100)}% of the new price.`,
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
// Once the seller picked a text version, title/description are owned by the seller graph (use_ai_text /
// keep_original / edit events, Architect #133): never PATCH them directly.
const draftFields = (d) => ({
  ...(d.text_source ? {} : { title: d.title, description: d.description }),
  category: d.category, condition: d.condition,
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
  if (draft.id) { await api.patch(`/api/listings/drafts/${draft.id}/`, body); return draft.id; }
  const { data } = await api.post("/api/listings/drafts/", body);
  return data.id;
}

/** Ask the research node for a price proposal. `attempt` is 1-based; the server caps at 3 (429). */
export async function researchPrice(draft, attempt, { extraDetails } = {}) {
  if (USE_MOCK) return mockResearch(draft, attempt);
  const id = await saveDraft(draft);
  const { data } = await api.post(`/api/listings/drafts/${id}/research-attempts/`, { extra_details: extraDetails || undefined });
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
    await api.patch(`/api/listings/drafts/${id}/`, form);
    const { data } = await api.post(`/api/listings/drafts/${id}/publish/`, {});
    return published(data);
  }
  return createListing({
    title: draft.title.trim(),
    category: draft.category,
    description: draft.text_source === "ai" || draft.text_source === "edited"
      ? draft.description.trim()
      : [draft.description?.trim(), draft.condition ? `Condition: ${conditionLabel(draft.condition)}` : ""].filter(Boolean).join("\n\n"),
    text_source: draft.text_source || "original",
    ai_title: draft.ai_title || undefined,
    ai_description: draft.ai_description || undefined,
    price: draft.price,
    location: draft.location?.trim(),
    condition: draft.condition,
    image: draft.image || undefined,
    contact_consent: consent ? "true" : "false",
    phone: consent ? draft.phone : undefined,
    whatsapp: consent ? draft.whatsapp : undefined,
  });
}

// ── AI ad writer (LangGraph write_ad node, #133 rework) ───────────────────
export const MAX_REWRITES = 3;
const numbersIn = (t) => (String(t).replace(/,/g, "").match(/\d+(?:\.\d+)?/g) || []).map(Number);

/** HARD RULE mirror of the backend post-check: every number in the AI text must exist in the seller's input. */
export function factsPreserved(input, ai) {
  const allowed = new Set(numbersIn(Object.values(input).filter((v) => typeof v === "string" || typeof v === "number").join(" ")));
  return numbersIn(`${ai.title} ${ai.description}`).every((n) => allowed.has(n));
}

const cap = (t) => t.trim().replace(/\s+/g, " ").replace(/\b([a-z])/g, (m) => m.toUpperCase());
const sentence = (t) => { const x = t.trim().replace(/\s+/g, " "); return x ? x[0].toUpperCase() + x.slice(1) + (/[.!?]$/.test(x) ? "" : ".") : ""; };

/* Mock write_ad: rephrases only what the seller gave us. Variant changes the wording on rewrite. */
async function mockWriteAd(d, variant) {
  await new Promise((r) => setTimeout(r, 900));
  const title = cap(`${d.title}${d.condition && !/new|good|fair/i.test(d.title) ? ` (${conditionLabel(d.condition)})` : ""}`).slice(0, 70);
  const openers = [
    `Selling my ${d.title.trim()} in ${conditionLabel(d.condition).toLowerCase() || "used"} condition.`,
    `Up for grabs: ${d.title.trim()}, well looked after and ready for a new owner.`,
    `${cap(d.title)} available for pickup in ${d.location?.trim() || "my city"}.`,
  ];
  const bullets = [
    d.category && `Category: ${d.category}`,
    d.condition && `Condition: ${conditionLabel(d.condition)}`,
    d.location && `Pickup: ${d.location.trim()}`,
    d.photoCount ? `Photos: ${d.photoCount}` : null,
  ].filter(Boolean);
  const description = [openers[(variant - 1) % 3], d.description ? sentence(d.description) : "",
    bullets.map((b) => `• ${b}`).join("\n"),
    `Condition note: ${d.condition ? `described by the seller as "${conditionLabel(d.condition)}".` : "please ask the seller."} Happy to answer questions.`]
    .filter(Boolean).join("\n\n");
  return { ai_title: title, ai_description: description, _mock: true };
}

/**
 * Ask the write_ad node for a polished title + description. Falls back to null (use the original)
 * on any error or if the facts check fails. `variant` = 1 + number of rewrites.
 */
export async function writeAd(draft, variant = 1) {
  const input = { title: draft.title, category: draft.category, condition: draft.condition, price: draft.price,
    location: draft.location, description: draft.description || "", photoCount: draft.image ? 1 : 0 };
  try {
    let ai;
    if (USE_MOCK) ai = await mockWriteAd(input, variant);
    else {
      // No write_ad event: the graph writes the text on the way to preview (#133). First view → read the
      // draft; Rewrite → {type:"rewrite"} and read response.card. rewrites_left lives inside the card.
      const card = variant > 1
        ? (await api.post("/api/seller/step", { draft_id: draft.id, event: { type: "rewrite" } })).data.card
        : (await api.get(`/api/listings/drafts/${draft.id}/`)).data;
      ai = { ai_title: card?.ai_title, ai_description: card?.ai_description, rewrites_left: card?.rewrites_left };
    }
    if (!ai?.ai_title || !ai?.ai_description) return null;
    return factsPreserved(input, { title: ai.ai_title, description: ai.ai_description }) ? ai : null;
  } catch {
    return null;
  }
}

/**
 * Preview choices go to the LangGraph seller graph (Architect, #133): use_ai_text | keep_original | rewrite |
 * edit{field,text}. The graph persists text_source on the draft (Backend #146). No-op in mock mode.
 */
export async function sendSellerEvent(draftId, event) {
  if (USE_MOCK || !draftId) return null;
  const { data } = await api.post("/api/seller/step", { draft_id: draftId, event });
  return data;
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
  const { data } = await api.get(`/api/listings/${listingId}/contact/`);
  return data;
}

// ── Validation shared by the form and the chat builder ────────────────────
/** Indian mobile: 10 digits starting 6–9, optional +91 / 0 prefix. Returns E.164 or null. */
export function normalizePhone(input) {
  const digits = String(input || "").replace(/[^\d]/g, "").replace(/^(91|0)(?=\d{10}$)/, "");
  return /^[6-9]\d{9}$/.test(digits) ? `+91${digits}` : null;
}

export const formatPhone = (e164) => (e164 ? `${e164.slice(0, 3)} ${e164.slice(3, 8)} ${e164.slice(8)}` : "");

// ── LangGraph seller agent (ADR 0003, Architect contract 2026-12-25) ─────────
// Every seller step goes through POST /api/seller/step. Research is automatic; publish
// only via POST /api/listings/drafts/<id>/publish/ (never POST /api/listings/ here).
export async function sellerStep(draftId, event) {
  const { data } = await api.post("/api/seller/step", { ...(draftId ? { draft_id: draftId } : {}), event });
  return data;
}
/** Photo: multipart PATCH on the draft (the graph only gets photos_saved{count}). */
export async function saveDraftPhoto(draftId, file) {
  const form = new FormData();
  form.append("image", file);
  const { data } = await api.patch(`/api/listings/drafts/${draftId}/`, form);
  return data;
}
/** Contact: the number goes to the draft only, never into a step event. */
export async function saveDraftContact(draftId, { phone, whatsapp }) {
  const { data } = await api.patch(`/api/listings/drafts/${draftId}/`, { contact_consent: true, phone, ...(whatsapp ? { whatsapp } : {}) });
  return data;
}
export async function publishDraft(draftId) {
  const { data } = await api.post(`/api/listings/drafts/${draftId}/publish/`, {});
  return published(data);
}
// Resume after reload: only the draft id and path (no personal data, no token).
const RESUME_KEY = "df-seller-draft";
export const loadSellerResume = () => { try { return JSON.parse(sessionStorage.getItem(RESUME_KEY)) || null; } catch { return null; } };
export const saveSellerResume = (v) => { try { if (v) sessionStorage.setItem(RESUME_KEY, JSON.stringify(v)); else sessionStorage.removeItem(RESUME_KEY); } catch { /* ignore */ } };
