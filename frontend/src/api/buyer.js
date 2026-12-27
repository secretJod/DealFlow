import api from "./client";

/*
 * Buyer deal agent (ADR 0006 §3).
 *   POST /api/buyer/step { session_id?, event } →
 *   { state, reply, ui: { type: "buyer_clarify"|"deals"|"market_reference"|"empty", ack, fields, choices,
 *     deals: [{ listing_id, title, price, city, distance_km, condition, image, market_estimate, below_market_pct, reasons[], score }],
 *     market_refs: [{ title, price, source_name, url, observed_at }] }, usage }
 *   Events: answer{text} · skip{field?} · refine{text} · save{listing_id} · contact{listing_id}
 */
const KEY = "dealflow.buyer.session";
export const loadBuyerSession = () => { try { return sessionStorage.getItem(KEY) || null; } catch { return null; } };
export const saveBuyerSession = (id) => { try { if (id) sessionStorage.setItem(KEY, id); else sessionStorage.removeItem(KEY); } catch { /* ignore */ } };

export async function buyerStep(sessionId, event) {
  const body = sessionId ? { session_id: sessionId, event } : { event };
  const { data } = await api.post("/api/buyer/step", body);
  const sid = data?.session_id || data?.state?.session_id || sessionId || null;
  return { ...data, session_id: sid };
}
