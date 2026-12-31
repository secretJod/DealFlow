import { Link } from "react-router-dom";
import { mediaUrl } from "../../api/client";
import { formatPrice } from "../../lib/format";
import { parseCitations } from "./citations";
import Icon from "../ui/Icon";

/** Compact listing card shown under an assistant reply; links to the detail page. */
function CitationCard({ listing, onNavigate }) {
  const img = listing.image_url || listing.image;
  return (
    <Link
      to={`/listings/${listing.id}`}
      onClick={onNavigate}
      className="flex items-center gap-3 rounded-xl border border-border bg-surface p-2 transition hover:border-brand-400 hover:shadow-card"
    >
      <div className="h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-surface-2">
        {img ? <img src={mediaUrl(img)} alt="" loading="lazy" className="h-full w-full object-cover" /> :
          <div className="flex h-full items-center justify-center text-muted"><Icon name="image" size={18} /></div>}
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-fg">{listing.title}</p>
        <p className="text-sm font-bold text-brand-600 dark:text-brand-400">{formatPrice(listing.price)}</p>
        {listing.location && <p className="truncate text-xs text-muted">{listing.location}</p>}
      </div>
      <Icon name="chevronRight" size={16} className="shrink-0 text-muted" />
    </Link>
  );
}

/**
 * Assistant reply: inline [listing:ID] chips + cards. Only IDs present in
 * `listings` (hydrated by Django from the DB) render; unknown IDs are dropped.
 */
function BotMessage({ text, listings = [], error = false, onNavigate }) {
  const { segments, cited } = parseCitations(text, listings);
  return (
    <div className="max-w-[88%] space-y-2">
      <div className={error
        ? "rounded-2xl rounded-tl-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-900/20 dark:text-red-200"
        : "rounded-2xl rounded-tl-md bg-surface-2 px-4 py-3 text-sm text-fg"}>
        <p className="whitespace-pre-wrap leading-relaxed">
          {segments.map((s, i) =>
            s.type === "text" ? <span key={i}>{s.text}</span> : (
              <Link key={i} to={`/listings/${s.listing.id}`} onClick={onNavigate} title={s.listing.title}
                className="mx-0.5 inline-flex items-center rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 align-baseline text-xs font-semibold text-brand-700 hover:bg-brand-100 dark:border-brand-800 dark:bg-brand-900/40 dark:text-brand-200">
                {s.listing.title.length > 26 ? `${s.listing.title.slice(0, 26)}…` : s.listing.title}
              </Link>
            ),
          )}
        </p>
      </div>
      {cited.length > 0 && (
        <ul className="space-y-2" aria-label="Listings mentioned">
          {cited.map((l) => <li key={l.id}><CitationCard listing={l} onNavigate={onNavigate} /></li>)}
        </ul>
      )}
    </div>
  );
}

export default BotMessage;
