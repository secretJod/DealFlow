import { useState } from "react";
import { Badge, Button, Icon } from "../ui";
import { formatPrice } from "../../lib/format";
import { MAX_REWRITES, conditionLabel } from "../../api/seller";

const SOURCE_LABEL = { ai: "AI-written text", edited: "Your edited text", original: "Your original text" };

/**
 * Live ad preview. When the AI wrote a version, the seller must choose:
 * Use AI text · Edit · Keep original · Rewrite (max 3). Publish only appears after that choice.
 */
function AdPreviewCard({ draft, imageUrl, ai, writing, rewritesLeft, onChooseText, onRewrite, onPublish, onEdit, publishing, published }) {
  const [editing, setEditing] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const choosing = Boolean(ai) && !draft.text_source && !published;
  const shown = choosing && !showOriginal ? { title: ai.ai_title, description: ai.ai_description } : { title: draft.title, description: draft.description };

  const startEdit = () => { setTitle(shown.title || ""); setBody(shown.description || ""); setEditing(true); };
  const saveEdit = () => {
    if (title.trim().length < 3) return;
    onChooseText("edited", { title: title.trim().slice(0, 200), description: body.trim() });
    setEditing(false);
  };

  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-surface shadow-card" aria-label="Ad preview">
      <div className="flex items-center justify-between border-b border-border bg-surface-2 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-muted">
        <span>{published ? "Live on DealFlow" : "Preview: not published yet"}</span>
        {draft.condition && <Badge>{conditionLabel(draft.condition)}</Badge>}
      </div>
      <div className="aspect-[4/3] bg-surface-2">
        {imageUrl ? <img src={imageUrl} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-muted"><Icon name="image" size={32} /></div>}
      </div>

      <div className="space-y-1 p-4">
        <p className="text-xl font-bold text-fg">{draft.price ? formatPrice(draft.price) : "Price not set"}</p>
        {writing ? (
          <p role="status" className="flex items-center gap-2 py-2 text-sm text-muted"><Icon name="sparkles" size={16} className="animate-pulse text-brand-500" /> Writing your ad…</p>
        ) : editing ? (
          <div className="space-y-2 pt-1">
            <label className="block text-xs font-semibold text-muted">Title
              <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className="mt-1 h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring/40" />
            </label>
            <label className="block text-xs font-semibold text-muted">Description
              <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={6} className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring/40" />
            </label>
            <p className="text-xs text-muted">Don't type phone numbers here: they're hidden automatically. Buyers reach you via "Show number".</p>
            <div className="flex gap-2"><Button size="sm" onClick={saveEdit}>Save text</Button><Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button></div>
          </div>
        ) : (
          <>
            <p className="font-medium text-fg">{shown.title || "Untitled"}</p>
            <p className="flex items-center gap-1 text-sm text-muted"><Icon name="pin" size={14} />{draft.location || "No city"} · {draft.category || "No category"}</p>
            {shown.description && <p className="whitespace-pre-line pt-1 text-sm text-muted">{shown.description}</p>}
          </>
        )}
        <p className="pt-1 text-xs text-muted">{draft.contact_consent ? `📞 Number shown to logged-in buyers${draft.whatsapp ? " · WhatsApp" : ""}` : "Contact number hidden"}</p>
        {choosing && !writing && !editing && (
          <div className="mt-2 flex items-center justify-between rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-700 dark:bg-brand-900/30 dark:text-brand-300">
            <span className="flex items-center gap-1"><Icon name="sparkles" size={14} /> {showOriginal ? "Your original text" : "AI-polished, facts unchanged"}</span>
            <button type="button" onClick={() => setShowOriginal((v) => !v)} aria-pressed={showOriginal} className="font-semibold underline">{showOriginal ? "Show AI version" : "Show original"}</button>
          </div>
        )}
        {draft.text_source && !published && <p className="pt-1 text-xs text-muted">Using: {SOURCE_LABEL[draft.text_source]}</p>}
      </div>

      {!published && !writing && !editing && (
        choosing ? (
          <div className="grid grid-cols-2 gap-2 border-t border-border p-3" role="group" aria-label="Choose ad text">
            <Button onClick={() => onChooseText("ai")}><Icon name="check" size={16} /> Use AI text</Button>
            <Button variant="secondary" onClick={startEdit}><Icon name="edit" size={16} /> Edit</Button>
            <Button variant="secondary" onClick={() => onChooseText("original")}>Keep original</Button>
            <Button variant="secondary" onClick={onRewrite} disabled={rewritesLeft <= 0}>
              <Icon name="sparkles" size={16} /> {rewritesLeft > 0 ? `Rewrite (${rewritesLeft} left)` : "No rewrites left"}
            </Button>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2 border-t border-border p-3">
            <Button variant="secondary" onClick={onEdit} disabled={publishing} className="flex-1">Edit details</Button>
            {draft.text_source && <Button variant="ghost" onClick={startEdit} disabled={publishing}>Edit text</Button>}
            <Button onClick={onPublish} loading={publishing} className="flex-1"><Icon name="check" size={16} /> Publish</Button>
          </div>
        )
      )}
    </div>
  );
}

export default AdPreviewCard;
