import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { errorMessage } from "../../api/listings";
import { MAX_REWRITES, formatPhone, publishListing, sendSellerEvent, writeAd } from "../../api/seller";
import { BUILD_STEPS } from "./steps";
import { formatPrice } from "../../lib/format";
import { cn } from "../../lib/cn";
import { useToast } from "../ui";
import Icon from "../ui/Icon";
import AdPreviewCard from "./AdPreviewCard";
import PriceResearch from "./PriceResearch";

const MAX_PHOTO = 5 * 1024 * 1024;

const display = (step, raw, value) => {
  if (step.input === "photo") return raw ? `📷 ${raw.name}` : "No photo";
  if (step.key === "price") return formatPrice(value);
  if (step.input === "phone" && value) return formatPhone(value);
  return raw === "" || raw == null ? "Skipped" : String(raw);
};

/**
 * Seller conversation inside the assistant panel. `steps` drives the questions; `extra` lets the
 * "Help me sell" flow inject its research phase (see SellerHelp). Nothing publishes without the Publish click.
 */
function SellerFlow({ steps = BUILD_STEPS, initialDraft = {}, intro, onExit }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [draft, setDraft] = useState(initialDraft);
  const [log, setLog] = useState(() => (intro ? [{ role: "bot", text: intro }] : []));
  const [idx, setIdx] = useState(0);
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const [publishing, setPublishing] = useState(false);
  const [published, setPublished] = useState(null);
  const [selfPrice, setSelfPrice] = useState(false);
  const [ai, setAi] = useState(null); // { ai_title, ai_description } from the write_ad node
  const [writing, setWriting] = useState(false);
  const [rewrites, setRewrites] = useState(0);
  const endRef = useRef(null);
  const inputRef = useRef(null);
  const fileRef = useRef(null);

  // Skip steps whose `when` is false or whose value was pre-filled (e.g. an approved price).
  const active = useMemo(() => steps.filter((s) => !s.when || s.when(draft)), [steps, draft]);
  const current = active[idx];
  const done = idx >= active.length;
  const imageUrl = useMemo(() => (draft.image ? URL.createObjectURL(draft.image) : null), [draft.image]);
  useEffect(() => () => imageUrl && URL.revokeObjectURL(imageUrl), [imageUrl]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
    if (current && current.input !== "chips") inputRef.current?.focus();
  }, [idx, log.length, current]);

  // Pre-filled steps are skipped silently.
  useEffect(() => {
    if (current?.prefilled?.(draft)) setIdx((i) => i + 1);
  }, [current, draft]);

  const answer = (raw) => {
    if (!current) return;
    const err = current.validate?.(typeof raw === "string" ? raw : raw ?? "", draft) || null;
    if (err) { setError(err); return; }
    const value = current.map ? current.map(raw, draft) : typeof raw === "string" ? raw.trim() : raw;
    setDraft((d) => ({ ...d, [current.key]: value }));
    setLog((l) => [...l, { role: "bot", text: current.ask }, { role: "user", text: display(current, raw, value) }]);
    setInput(""); setError("");
    setIdx((i) => i + 1);
  };

  const skip = () => {
    setDraft((d) => ({ ...d, [current.key]: current.input === "photo" ? null : "" }));
    setLog((l) => [...l, { role: "bot", text: current.ask }, { role: "user", text: current.skip }]);
    setInput(""); setError("");
    setIdx((i) => i + 1);
  };

  const onPhoto = (file) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError("That file isn't an image.");
    if (file.size > MAX_PHOTO) return setError("Photos must be under 5 MB.");
    answer(file);
  };

  const editFrom = (key) => {
    const i = active.findIndex((s) => s.key === key);
    setLog((l) => [...l, { role: "bot", text: "No problem. Let's change it." }]);
    // Changed facts → the AI text must be rewritten from the new answers.
    setAi(null); setRewrites(0);
    setDraft((d) => {
      // eslint-disable-next-line no-unused-vars
      const { original_title, original_description, ai_title, ai_description, text_source, ...rest } = d;
      return { ...rest, title: original_title ?? d.title, description: original_description ?? d.description };
    });
    setIdx(i >= 0 ? i : 0);
  };

  // write_ad: once every question is answered, ask the AI to polish the text (both paths).
  const askWriter = async (variant) => {
    setWriting(true);
    const result = await writeAd(draft, variant);
    setWriting(false);
    setAi(result);
    if (!result) setLog((l) => [...l, { role: "bot", text: "I couldn't polish the text this time, so your ad uses your own words." }]);
  };
  useEffect(() => {
    if (done && !ai && !writing && !draft.text_source && !published) askWriter(1);
  }, [done]); // eslint-disable-line react-hooks/exhaustive-deps

  const chooseText = (source, edited) => {
    const event = source === "ai" ? { type: "use_ai_text" } : source === "original" ? { type: "keep_original" } : null;
    if (event) sendSellerEvent(draft.id, event).catch(() => setError("Couldn't save your choice. Please try again."));
    else if (edited) {
      sendSellerEvent(draft.id, { type: "edit", field: "title", text: edited.title })
        .then(() => sendSellerEvent(draft.id, { type: "edit", field: "description", text: edited.description }))
        .catch(() => setError("Couldn't save your edit. Please try again."));
    }
    setDraft((d) => {
      const original = { original_title: d.original_title ?? d.title, original_description: d.original_description ?? d.description ?? "" };
      const base = { ...d, ...original, ai_title: ai?.ai_title, ai_description: ai?.ai_description, text_source: source };
      if (source === "ai") return { ...base, title: ai.ai_title, description: ai.ai_description };
      if (source === "edited") return { ...base, title: edited.title, description: edited.description };
      return { ...base, title: original.original_title, description: original.original_description };
    });
    setLog((l) => [...l, { role: "user", text: { ai: "Use AI text", edited: "Edited the text", original: "Keep original" }[source] }]);
  };
  const rewrite = () => {
    if (rewrites >= MAX_REWRITES) return;
    setRewrites((n) => n + 1);
    setLog((l) => [...l, { role: "user", text: "Rewrite" }]);
    askWriter(rewrites + 2);
  };

  const publish = async () => {
    setPublishing(true);
    try {
      const listing = await publishListing(draft);
      setPublished(listing);
      setLog((l) => [...l, { role: "bot", text: "🎉 Your ad is live!" }]);
      toast.success("Listing published");
    } catch (err) {
      // Field error from the backend (#164): reopen that question with the message by its chips.
      const conditionError = err.response?.data?.condition?.[0];
      if (conditionError) {
        editFrom("condition");
        setError(conditionError);
        return;
      }
      setError(errorMessage(err, "Couldn't publish. Please try again."));
    } finally {
      setPublishing(false);
    }
  };

  // Research step: show the proposal loop until approved, or fall back to a normal price question.
  const researching = current?.input === "research" && !selfPrice;
  const interlude = researching ? (
    <PriceResearch key={idx} draft={draft}
      onApprove={(price) => { setDraft((d) => ({ ...d, price: String(price) })); setLog((l) => [...l, { role: "bot", text: `Great, your price is ${formatPrice(price)}. Let's finish your ad.` }]); setIdx((i) => i + 1); }}
      onSelfPrice={() => setSelfPrice(true)} setDraftId={(id) => setDraft((d) => ({ ...d, id }))} />
  ) : null;
  const field = current?.input === "research" ? "number" : current?.input;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-2 text-xs text-muted">
        <span>{done ? "Review" : `Step ${Math.min(idx + 1, active.length)} of ${active.length}`}</span>
        <button type="button" onClick={onExit} className="font-semibold hover:text-fg">Exit seller mode</button>
      </div>
      <div className="h-1 bg-surface-2"><div className="h-1 bg-brand-600 transition-all" style={{ width: `${Math.round((Math.min(idx, active.length) / active.length) * 100)}%` }} /></div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {log.map((m, i) => (
          <div key={i} className={cn("w-fit max-w-[85%] whitespace-pre-line rounded-2xl px-4 py-2.5 text-sm", m.role === "user" ? "ml-auto bg-brand-600 text-white" : "bg-surface-2 text-fg")}>{m.text}</div>
        ))}
        {interlude}
        {!interlude && current && <div className="max-w-[85%] rounded-2xl bg-surface-2 px-4 py-2.5 text-sm text-fg">{current.ask}</div>}
        {!interlude && done && (
          <>
            {!published && <div className="max-w-[85%] rounded-2xl bg-surface-2 px-4 py-2.5 text-sm text-fg">Here's your ad. {ai && !draft.text_source ? <>I've written your ad from your answers. Pick <strong>Use AI text</strong>, edit it, keep your original, or ask for a rewrite.</> : <>Check it, then click <strong>Publish</strong> when you're happy.</>}</div>}
            <AdPreviewCard draft={draft} imageUrl={imageUrl} ai={ai} writing={writing} rewritesLeft={ai?.rewrites_left ?? MAX_REWRITES - rewrites}
              onChooseText={chooseText} onRewrite={rewrite} onPublish={publish} onEdit={() => editFrom("title")} publishing={publishing} published={Boolean(published)} />
            {published && (
              <div className="flex gap-2">
                <button type="button" onClick={() => navigate(`/listings/${published.id}`)} className="rounded-full bg-brand-600 px-4 py-2 text-sm font-semibold text-white">View listing</button>
                <button type="button" onClick={onExit} className="rounded-full border border-border px-4 py-2 text-sm font-semibold text-fg">Done</button>
              </div>
            )}
          </>
        )}
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        <div ref={endRef} />
      </div>

      {!interlude && current && (
        <div className="space-y-2 border-t border-border p-3">
          {current.chips && (
            <div className="flex flex-wrap gap-2" role="group" aria-label="Quick replies">
              {current.chips.map((c) => (
                <button key={c} type="button" onClick={() => answer(c)} className="rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-100 dark:border-brand-800 dark:bg-brand-900/30 dark:text-brand-300">{c}</button>
              ))}
            </div>
          )}
          {field === "photo" ? (
            <div className="flex gap-2">
              <input ref={fileRef} type="file" accept="image/*" className="sr-only" onChange={(e) => onPhoto(e.target.files?.[0])} aria-label="Upload a photo" />
              <button type="button" ref={inputRef} onClick={() => fileRef.current?.click()} className="flex flex-1 items-center justify-center gap-2 rounded-xl border-2 border-dashed border-border py-4 text-sm font-semibold text-fg hover:border-brand-500">
                <Icon name="upload" size={18} /> Upload photo (max 5 MB)
              </button>
              <button type="button" onClick={skip} className="rounded-xl px-3 text-sm text-muted hover:text-fg">{current.skip}</button>
            </div>
          ) : field !== "chips" && (
            <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); answer(input); }}>
              {field === "textarea" ? (
                <textarea ref={inputRef} rows={2} value={input} onChange={(e) => setInput(e.target.value)} placeholder={current.placeholder} aria-label={current.ask}
                  className="flex-1 resize-none rounded-xl border border-border bg-surface px-3 py-2 text-sm text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring/40" />
              ) : (
                <input ref={inputRef} value={input} onChange={(e) => setInput(e.target.value)} placeholder={current.placeholder} aria-label={current.ask}
                  type={field === "number" ? "number" : field === "phone" ? "tel" : "text"} inputMode={field === "number" ? "numeric" : field === "phone" ? "tel" : undefined}
                  className="h-11 flex-1 rounded-xl border border-border bg-surface px-3 text-sm text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring/40" />
              )}
              {current.skip && <button type="button" onClick={skip} className="h-11 px-2 text-sm text-muted hover:text-fg">{current.skip}</button>}
              <button type="submit" aria-label="Send answer" className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white hover:bg-brand-700"><Icon name="send" size={18} /></button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}

export default SellerFlow;
