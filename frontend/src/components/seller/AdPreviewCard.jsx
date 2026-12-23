import { Badge, Button, Icon } from "../ui";
import { formatPrice } from "../../lib/format";

/** Live preview of the ad as buyers will see it. Publishing needs an explicit click. */
function AdPreviewCard({ draft, imageUrl, onPublish, onEdit, publishing, published }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-surface shadow-card" aria-label="Ad preview">
      <div className="flex items-center justify-between border-b border-border bg-surface-2 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-muted">
        <span>{published ? "Live on DealFlow" : "Preview: not published yet"}</span>
        {draft.condition && <Badge>{draft.condition}</Badge>}
      </div>
      <div className="aspect-[4/3] bg-surface-2">
        {imageUrl ? (
          <img src={imageUrl} alt="" className="h-full w-full object-cover" />
        ) : (
          <div className="flex h-full items-center justify-center text-muted"><Icon name="image" size={32} /></div>
        )}
      </div>
      <div className="space-y-1 p-4">
        <p className="text-xl font-bold text-fg">{draft.price ? formatPrice(draft.price) : "Price not set"}</p>
        <p className="font-medium text-fg">{draft.title || "Untitled"}</p>
        <p className="flex items-center gap-1 text-sm text-muted"><Icon name="pin" size={14} />{draft.location || "No city"} · {draft.category || "No category"}</p>
        {draft.description && <p className="line-clamp-3 pt-1 text-sm text-muted">{draft.description}</p>}
        <p className="pt-1 text-xs text-muted">
          {draft.contact_consent ? `📞 Number shown to logged-in buyers${draft.whatsapp ? " · WhatsApp" : ""}` : "Contact number hidden"}
        </p>
      </div>
      {!published && (
        <div className="flex gap-2 border-t border-border p-3">
          <Button variant="secondary" onClick={onEdit} disabled={publishing} className="flex-1">Edit details</Button>
          <Button onClick={onPublish} loading={publishing} className="flex-1"><Icon name="check" size={16} /> Publish</Button>
        </div>
      )}
    </div>
  );
}

export default AdPreviewCard;
