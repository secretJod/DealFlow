import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { buyerStep, loadBuyerSession, saveBuyerSession } from "../api/buyer";
import { chatErrorMessage } from "../api/chat";
import { conditionLabel } from "../api/seller";
import { formatPrice } from "../lib/format";
import { Badge, Button, Icon, Spinner } from "../components/ui";

const isPrice = (v) => Number.isFinite(Number(v)) && Number(v) > 0 && v !== null && v !== "";
const seen = (iso) => {
  const t = new Date(iso);
  if (!iso || Number.isNaN(t.getTime())) return "";
  const d = Math.floor((Date.now() - t.getTime()) / 86400000);
  return d <= 0 ? "seen today" : d === 1 ? "seen yesterday" : d < 30 ? `seen ${d} days ago` : `seen ${t.toLocaleDateString("en-IN")}`;
};
const OPENER = "Hi! What are you looking to buy, and what's your budget?";

function DealCard({ deal, saved, onSave, onContact, busy }) {
  const pct = Number(deal.below_market_pct);
  return (
    <li data-deal={deal.listing_id} className="flex gap-3 rounded-xl border border-border bg-surface p-3">
      {deal.image && <img src={deal.image} alt="" loading="lazy" className="h-20 w-20 flex-none rounded-lg object-cover" />}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-2">
          <Link to={`/listings/${deal.listing_id}`} className="font-medium hover:underline">{deal.title}</Link>
          <span className="font-semibold">{formatPrice(deal.price)}</span>
          {Number.isFinite(pct) && pct > 0 && <span data-below-market><Badge tone="success">{Math.round(pct)}% below market</Badge></span>}
        </div>
        <p className="text-xs text-muted">
          {[deal.city, Number.isFinite(Number(deal.distance_km)) && deal.distance_km !== null ? `${Math.round(deal.distance_km)} km away` : "",
            conditionLabel(deal.condition), isPrice(deal.market_estimate) ? `market ~${formatPrice(deal.market_estimate)}` : "no market estimate"]
            .filter(Boolean).join(" · ")}
        </p>
        {deal.reasons?.length > 0 && (
          <ul className="mt-1 list-disc pl-4 text-sm" aria-label="Why this is a good deal">
            {deal.reasons.slice(0, 4).map((r) => <li key={r}>{r}</li>)}
          </ul>
        )}
        <div className="mt-2 flex gap-2">
          <Button size="sm" variant="secondary" disabled={busy || saved} onClick={onSave}>
            {saved ? "Saved" : "Save"}
          </Button>
          <Button size="sm" disabled={busy} onClick={onContact}>Contact seller</Button>
        </div>
      </div>
    </li>
  );
}

function MarketRefs({ refs }) {
  if (!refs?.length) return null;
  return (
    <section data-market-refs aria-label="Market reference" className="rounded-xl border border-dashed border-border p-3">
      <h3 className="text-sm font-semibold">Market reference: not for sale here</h3>
      <p className="text-xs text-muted">Prices seen elsewhere, so you know what's fair. You can't buy these on DealFlow.</p>
      <ul className="mt-2 space-y-1 text-sm">
        {refs.slice(0, 6).map((r, i) => {
          const safe = /^https?:\/\//i.test(r.url || "");
          return (
            <li key={`${r.url}-${i}`} data-market-ref>
              {safe ? <a href={r.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{r.title}</a> : r.title}
              {isPrice(r.price) && <span className="ml-2 font-medium">{formatPrice(r.price)}</span>}
              <span className="ml-2 text-xs text-muted">{[r.source_name, seen(r.observed_at)].filter(Boolean).join(" · ")}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default function BuyChat() {
  const [sessionId, setSessionId] = useState(loadBuyerSession);
  const [msgs, setMsgs] = useState([{ role: "assistant", text: OPENER }]);
  const [step, setStep] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(() => new Set());
  const endRef = useRef(null);
  useEffect(() => { endRef.current?.scrollIntoView?.({ block: "end" }); }, [msgs, step]);

  const ui = step?.ui && typeof step.ui === "object" ? step.ui : {};
  const hasResults = ["deals", "market_reference", "empty"].includes(ui.type);

  async function send(event, echo) {
    if (busy) return null;
    setBusy(true); setError("");
    if (echo) setMsgs((m) => [...m, { role: "user", text: echo }]);
    try {
      const res = await buyerStep(sessionId, event);
      setSessionId(res.session_id); saveBuyerSession(res.session_id);
      const say = res.reply || res.notice;
      if (say) setMsgs((m) => [...m, { role: "assistant", text: say }]);
      const ids = res.state?.buyer?.saved_ids;
      if (Array.isArray(ids)) setSaved(new Set(ids));
      setStep(res);
      return res;
    } catch (err) { setError(chatErrorMessage(err)); return null; }
    finally { setBusy(false); }
  }
  const submit = (e) => {
    e?.preventDefault();
    const t = text.trim();
    if (!t) return;
    setText("");
    send({ type: hasResults ? "refine" : "answer", text: t }, t);
  };
  const save = async (id) => { if (await send({ type: "save", listing_id: id })) setSaved((s) => new Set(s).add(id)); };
  // The agent never sees numbers: it records intent, then the listing page's consent-gated reveal shows them.
  const contact = async (id) => { if (await send({ type: "contact", listing_id: id })) window.location.assign(`/listings/${id}#contact`); };
  const restart = () => { saveBuyerSession(null); setSessionId(null); setStep(null); setSaved(new Set()); setMsgs([{ role: "assistant", text: OPENER }]); };

  const city = step?.state?.slots?.city || step?.slots?.city;
  const chips = ["Cheaper", "Closer", "Newer", ...(city ? [`Only ${city}`] : [])];

  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Find me a deal</h1>
        <Button size="sm" variant="ghost" onClick={restart}>Start over</Button>
      </div>
      <div aria-live="polite" className="space-y-3">
        {msgs.map((m, i) => (
          <p key={i} className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${m.role === "user" ? "ml-auto bg-brand text-white" : "bg-surface-2"}`}>{m.text}</p>
        ))}
        {ui.type === "buyer_clarify" && (
          <div className="space-y-2">
            {ui.ack && <p data-clarify-ack className="text-sm text-muted">{ui.ack}</p>}
            {Object.entries(ui.choices || {}).map(([f, opts]) => (
              <div key={f} role="group" aria-label={`Choose ${f}`} className="flex flex-wrap gap-2">
                {(opts || []).map((o) => (
                  <Button key={o} size="sm" variant="secondary" disabled={busy} onClick={() => send({ type: "answer", text: String(o) }, String(o))}>{o}</Button>
                ))}
              </div>
            ))}
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => send({ type: "skip" }, "I don't know")}>Don't know</Button>
          </div>
        )}
        {ui.type === "deals" && ui.deals?.length > 0 && (
          <ul data-deals className="space-y-3">
            {ui.deals.map((d) => (
              <DealCard key={d.listing_id} deal={d} busy={busy} saved={saved.has(d.listing_id)}
                onSave={() => save(d.listing_id)} onContact={() => contact(d.listing_id)} />
            ))}
          </ul>
        )}
        {(ui.type === "deals" || ui.type === "market_reference") && <MarketRefs refs={ui.market_refs} />}
        {ui.type === "empty" && (
          <p data-empty className="rounded-xl border border-border p-3 text-sm">
            No listings match yet. Try a higher budget or a wider area, or check back soon.
          </p>
        )}
        {hasResults && (
          <div role="group" aria-label="Refine results" className="flex flex-wrap gap-2">
            {chips.map((c) => (
              <Button key={c} size="sm" variant="secondary" disabled={busy} onClick={() => send({ type: "refine", text: c }, c)}>{c}</Button>
            ))}
          </div>
        )}
        {busy && <p className="flex items-center gap-2 text-sm text-muted"><Spinner size={14} /> Looking for deals…</p>}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div ref={endRef} />
      </div>
      <form onSubmit={submit} className="mt-4 flex gap-2">
        <input aria-label={hasResults ? "Refine your search" : "Your answer"} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={hasResults ? "e.g. only Mumbai, with bill" : "e.g. a used Honda Shine under ₹60,000 in Mumbai"}
          className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
        <Button type="submit" disabled={busy || !text.trim()}>Send</Button>
      </form>
    </div>
  );
}
