// Citation markers the AI puts in replies, e.g. "…[listing:41]…" (ADR 0002).
const MARKER = /\[listing:(\d+)\]/g;

/**
 * Split a reply into text and citation segments.
 * Only IDs present in `listings` (hydrated by Django from the DB) are kept;
 * unknown or deleted IDs are stripped so the UI never shows an invented product.
 * Returns { segments: [{type:"text",text}|{type:"cite",listing}], cited: [listing] }.
 */
export function parseCitations(text = "", listings = []) {
  const byId = new Map(listings.map((l) => [Number(l.id), l]));
  const segments = [];
  const cited = [];
  const seen = new Set();
  let last = 0;

  for (const m of text.matchAll(MARKER)) {
    if (m.index > last) segments.push({ type: "text", text: text.slice(last, m.index) });
    last = m.index + m[0].length;
    const listing = byId.get(Number(m[1]));
    if (!listing) continue; // hallucinated / deleted → drop silently
    segments.push({ type: "cite", listing });
    if (!seen.has(listing.id)) {
      seen.add(listing.id);
      cited.push(listing);
    }
  }
  if (last < text.length) segments.push({ type: "text", text: text.slice(last) });

  // Listings returned but never cited inline still get a card (after cited ones).
  for (const l of listings) if (!seen.has(l.id)) cited.push(l);

  return { segments, cited };
}
