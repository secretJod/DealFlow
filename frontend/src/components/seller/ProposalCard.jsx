import { Badge, Button, Icon } from "../ui";
import { formatPrice } from "../../lib/format";

const KIND = { dealflow: "DealFlow", web: "Web", model: "Price model" };

/** Research-node price proposal: suggested price, range, reasons, sources + Approve / Reject. */
function ProposalCard({ proposal, onApprove, onReject, decided }) {
  const p = proposal;
  return (
    <div className="overflow-hidden rounded-2xl border border-brand-200 bg-surface shadow-card dark:border-brand-800" aria-label="Price proposal">
      <div className="flex items-center justify-between bg-brand-50 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:bg-brand-900/30 dark:text-brand-300">
        <span className="flex items-center gap-1"><Icon name="sparkles" size={14} /> Price suggestion · try {p.attempt} of 3</span>
        <Badge tone={p.confidence === "high" ? "success" : "brand"}>{p.confidence === "none" ? "no" : p.confidence} confidence</Badge>
      </div>
      {p.suggested_price == null ? (
        <div className="p-4 text-sm text-muted"><p className="font-semibold text-fg">Not enough data for a reliable price yet.</p>{p.missing?.length > 0 && <p className="mt-1">Missing: {p.missing.join(", ")}</p>}</div>
      ) : (
      <div className="p-4">
        <p className="text-xs text-muted">Suggested price</p>
        <p className="text-3xl font-extrabold text-fg">{formatPrice(p.suggested_price)}</p>
        <p className="mt-1 text-sm text-muted">Fair range: <strong className="text-fg">{formatPrice(p.low)} – {formatPrice(p.high)}</strong></p>
        <h4 className="mt-4 text-sm font-semibold text-fg">Why</h4>
        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-muted">{p.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        {p.sources?.length > 0 && (
          <>
            <h4 className="mt-4 text-sm font-semibold text-fg">Sources</h4>
            <ul className="mt-1 space-y-1 text-sm">
              {p.sources.map((s) => (
                <li key={s.url}>
                  <a href={s.url} target={s.url.startsWith("/") ? undefined : "_blank"} rel="noopener noreferrer" className="inline-flex items-center gap-1 text-brand-600 hover:underline dark:text-brand-400">
                    <Badge>{KIND[s.kind] || s.kind}</Badge> {s.title}{s.price ? ` · ${formatPrice(s.price)}` : ""}
                  </a>
                </li>
              ))}
            </ul>
          </>
        )}
        {p._mock && <p className="mt-3 text-xs text-muted">Demo data: live research arrives with the AI service PR.</p>}
      </div>
      )}
      {!decided && p.suggested_price != null && (
        <div className="flex gap-2 border-t border-border p-3">
          <Button variant="secondary" onClick={onReject} className="flex-1"><Icon name="x" size={16} /> Reject</Button>
          <Button onClick={onApprove} className="flex-1"><Icon name="check" size={16} /> Approve {formatPrice(p.suggested_price)}</Button>
        </div>
      )}
    </div>
  );
}

export default ProposalCard;
