import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  conditionLabel, toConditionValue, loadSellerResume, normalizePhone, publishDraft, saveDraftContact, saveDraftPhoto,
  saveSellerResume, sellerStep,
} from "../../api/seller";
import { mediaUrl } from "../../api/client";
import { formatPrice } from "../../lib/format";
import { cn } from "../../lib/cn";
import { Badge, Button, Icon } from "../ui";
import { useToast } from "../ui/Toast";

/*
 * Server-driven seller assistant (ADR 0003, Architect contract 2026-12-25).
 * Every step is POST /api/seller/step; the LangGraph agent decides what comes next and we render
 * `reply` + a component picked by `ui.type`. Research runs automatically inside a step.
 * Publish only via POST /api/listings/drafts/<id>/publish/.
 */
const MAX_PHOTO = 5 * 1024 * 1024;
const PATH_LABEL = { self: "List it myself", help: "Help me sell (AI)" };
const DECIDE_LABEL = { own: "Set my own price", retry: "Retry" };

/** "**bold**" from the graph → <strong>. */
function Rich({ text }) {
  return String(text || "").split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : <span key={i}>{part}</span>);
}

const sourceHref = (s) => {
  const src = String(s.source || s.url || "");
  const m = src.match(/^listing:(\d+)$/);
  return m ? `/listings/${m[1]}` : src;
};
const KIND = { listing: "DealFlow", web: "Web", web_used: "Web · used", web_new: "Web · new (reference)", market: "Market data", kb: "Market data", market_used: "Market data", market_new: "Market data · new (reference)" };
/** Which research path produced the proposal (knowledge base first, else live web). */
const PATH_BADGE = {
  kb: { label: "From our market data", icon: "tag" },
  web: { label: "Searched the web now", icon: "search" },
  mixed: { label: "Market data + web search", icon: "sparkles" },
};
const pathOf = (ui) => {
  // ADR 0003 §9.1: research_path = "kb" | "web" | "mixed" (mirrored to proposal).
  const p = String(ui.research_path || ui.path || "").toLowerCase();
  if (p === "mixed") return "mixed";
  if (p.includes("kb")) return "kb";
  if (p.includes("web")) return "web";
  return null;
};
/** "Observed 3 Dec 2026" / "today" from an ISO date; "" when missing or invalid. */
const observedLabel = (iso) => {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const days = Math.floor((Date.now() - d.getTime()) / 86400000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};
const hostOf = (href) => { try { return /^https?:/.test(href) ? new URL(href).hostname.replace(/^www\./, "") : ""; } catch { return ""; } };

const RESEARCH_NODES = new Set(["plan_queries", "web_research", "extract_prices", "combine", "propose", "clarify"]);
function busyLabel(node, step) {
  if (node === "understand" && !step?.understood) return "Understanding your item…";
  if (RESEARCH_NODES.has(node) || step?.state?.pending_field === "age_months") return "Searching the web and reading listings… (up to ~15 s)";
  return "Thinking…";
}

/** Fields of the understand node, in display order. */
const DETAIL_FIELDS = [
  ["category", "Category"], ["brand", "Brand"], ["model", "Model"], ["variant", "Variant"], ["year", "Year"],
  ["age_months", "Age"], ["km", "Km driven"], ["usage", "Usage"], ["condition", "Condition"], ["defects", "Defects"], ["city", "City"], ["accessories", "Accessories"],
];
const showDetail = (k, v) => {
  if (v == null || v === "" || (Array.isArray(v) && !v.length)) return "";
  if (Array.isArray(v)) return v.join(", ");
  if (k === "condition") return conditionLabel(v) || String(v);
  if (k === "km" && !Number.isNaN(Number(v))) return `${Number(v).toLocaleString("en-IN")} km`;
  if (k === "age_months" && !Number.isNaN(Number(v))) { const m = Number(v); return m >= 12 && m % 12 === 0 ? `${m / 12} year${m > 12 ? "s" : ""}` : `${m} months`; }
  return String(v);
};

const LISTS = new Set(["defects", "accessories"]);
const NUMS = new Set(["year", "age_months", "km"]);
const rawDetail = (k, v) => (v == null ? "" : Array.isArray(v) ? v.join(", ") : String(v));
const emptyToNull = (v) => (v == null || v === "" || (Array.isArray(v) && !v.length) ? null : v);
const parseDetail = (k, v) => {
  if (!v) return null;
  if (LISTS.has(k)) return v.split(",").map((x) => x.trim()).filter(Boolean);
  if (NUMS.has(k)) { const n = Number(v.replace(/[^\d.]/g, "")); return Number.isFinite(n) && v.trim() ? n : null; }
  if (k === "condition") return toConditionValue(v) || v;
  return v;
};

/** "Here's what I understood" (ADR 0003 §8.3): shown next to the clarify question / research. Edits → edit_understood. */
function Understood({ details, onSave }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState(() => Object.fromEntries(DETAIL_FIELDS.map(([k]) => [k, k === "condition" ? conditionLabel(details[k]) || rawDetail(k, details[k]) : rawDetail(k, details[k])])));
  const rows = DETAIL_FIELDS.filter(([k]) => showDetail(k, details[k]));
  const save = () => {
    const changed = {};
    for (const [k] of DETAIL_FIELDS) {
      const v = parseDetail(k, form[k].trim());
      if (JSON.stringify(emptyToNull(v)) !== JSON.stringify(emptyToNull(details[k]))) changed[k] = v;
    }
    if (!Object.keys(changed).length) return setEditing(false);
    onSave(changed);
  };
  return (
    <div className="rounded-2xl border border-border bg-surface p-4 text-sm shadow-card" aria-label="Here's what I understood">
      <p className="mb-2 flex items-center gap-1 font-semibold text-fg"><Icon name="sparkles" size={14} /> Here's what I understood</p>
      {!editing ? (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
            {rows.map(([k, label]) => (
              <div key={k} className="contents"><dt className="text-muted">{label}</dt><dd className="text-fg">{showDetail(k, details[k])}</dd></div>
            ))}
          </dl>
          {!rows.length && <p className="text-muted">Nothing yet. Tap Edit to add details.</p>}
          <div className="mt-3"><Button size="sm" variant="secondary" onClick={() => setEditing(true)}>Edit details</Button></div>
        </>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); save(); }} className="space-y-2">
          <div className="grid grid-cols-2 gap-2">
            {DETAIL_FIELDS.map(([k, label]) => (
              <label key={k} className="text-xs text-muted">{label}
                <input value={form[k]} onChange={(e) => setForm((f) => ({ ...f, [k]: e.target.value }))} aria-label={label}
                  className="mt-0.5 h-9 w-full rounded-lg border border-border bg-surface px-2 text-sm text-fg" />
              </label>
            ))}
          </div>
          <div className="flex gap-2">
            <Button type="submit" size="sm">Save</Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
          </div>
        </form>
      )}
    </div>
  );
}

function SellerAgentFlow({ mode, onExit }) {
  const toast = useToast();
  const resume = useRef(loadSellerResume());
  const [draftId, setDraftId] = useState(null);
  const [log, setLog] = useState([]);
  const [step, setStep] = useState(null); // last /api/seller/step response
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null); // { message, retry }
  const [input, setInput] = useState("");
  const [published, setPublished] = useState(null);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" }); // braces: newer Chromium returns a Promise here
  }, [log, step, busy]);

  const say = (role, text) => text && setLog((l) => [...l, { role, text }]);

  const send = useCallback(async (event, { echo, id } = {}) => {
    if (echo) say("user", echo);
    setBusy(true);
    setError(null);
    try {
      const res = await sellerStep(id ?? draftId, event);
      setDraftId(res.draft_id);
      saveSellerResume({ id: res.draft_id, mode });
      say("bot", res.reply);
      setStep(res);
      setInput("");
      return res;
    } catch (err) {
      const status = err.response?.status;
      const data = err.response?.data || {};
      if (data.draft_id) setDraftId(data.draft_id);
      const message = status === 429 ? "You're going a bit fast. Wait a moment, then try again."
        : data.reply || data.error?.message || "The assistant didn't answer. Please try again.";
      setError({ message, retry: () => send(event, { id }) });
      return null;
    } finally {
      setBusy(false);
    }
  }, [draftId, mode]);

  // Start (or resume after a reload) once.
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const r = resume.current;
    if (r?.id && (!mode || r.mode === mode)) {
      say("bot", "Welcome back! Picking up where you left off.");
      send({ type: "resume" }, { id: r.id });
      return;
    }
    (async () => {
      const first = await send({ type: "start" }, { id: null });
      if (first && mode && first.node === "choose_path") {
        send({ type: "choose", path: mode === "help" ? "help" : "self" }, { echo: PATH_LABEL[mode === "help" ? "help" : "self"], id: first.draft_id });
      }
    })();
  }, [mode, send]);

  const node = step?.node;
  // ADR 0003 §8: ui may be a bare string ("understood_card", "price_proposal") or an object.
  const rawUi = step?.ui;
  const ui = typeof rawUi === "string" ? { type: rawUi, ...(step?.proposal || {}) } : rawUi || {};
  const understood = step?.understood || ui.understood || step?.state?.understood || null;
  const isProposal = ui.type === "proposal" || ui.type === "price_proposal";
  const freeText = ui.type === "free_text" || (ui.type === "text" && node === "understand" && !understood);

  // ── Actions ────────────────────────────────────────────────────────────
  const answer = (text, echo = text) => text.trim() && send({ type: "answer", text: text.trim() }, { echo });

  const onChoice = (opt) => {
    if (node === "choose_path") return send({ type: "choose", path: opt }, { echo: PATH_LABEL[opt] || opt });
    if (node === "decide") {
      if (opt === "approve") return send({ type: "approve" }, { echo: "Approve" });
      if (opt === "own") return send({ type: "reject", choice: "own" }, { echo: DECIDE_LABEL.own });
      if (opt === "retry") return send({ type: "reject", choice: "retry", ...(input.trim() ? { text: input.trim() } : {}) }, { echo: input.trim() ? `Retry: ${input.trim()}` : "Retry" });
    }
    return answer(opt, optionLabel(node, opt));
  };

  const onPhoto = async (file) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError({ message: "That file isn't an image." });
    if (file.size > MAX_PHOTO) return setError({ message: "Photos must be under 5 MB." });
    setBusy(true);
    try {
      await saveDraftPhoto(draftId, file);
    } catch {
      setBusy(false);
      return setError({ message: "Couldn't upload the photo. Please try again." });
    }
    setBusy(false);
    send({ type: "photos_saved", count: 1 }, { echo: "📷 Photo added" });
  };

  const onContact = async ({ phone, whatsapp }) => {
    setBusy(true);
    try {
      await saveDraftContact(draftId, { phone, whatsapp });
    } catch (err) {
      setBusy(false);
      const d = err.response?.data || {};
      return setError({ message: d.phone?.[0] || d.whatsapp?.[0] || "Couldn't save your number. Please try again." });
    }
    setBusy(false);
    // Never send the number itself in a step event.
    send({ type: "contact_saved", phone: true, whatsapp: Boolean(whatsapp) }, { echo: "📞 Contact details saved" });
  };

  const publish = async () => {
    setBusy(true);
    setError(null);
    try {
      const listing = await publishDraft(draftId);
      setPublished(listing);
      saveSellerResume(null);
      say("bot", "🎉 Your ad is live!");
      toast.success("Listing published");
    } catch (err) {
      const d = err.response?.data || {};
      if (d.error?.code === "incomplete") setError({ message: `Fill in the missing details first: ${(d.error.missing || []).join(", ")}.` });
      else if (d.condition?.[0]) setError({ message: d.condition[0] });
      else if (err.response?.status === 409) { say("bot", d.reply); if (d.ui) setStep((s) => ({ ...s, ui: d.ui })); }
      else setError({ message: d.reply || d.error?.message || "Couldn't publish. Please try again.", retry: publish });
    } finally {
      setBusy(false);
    }
  };

  const restart = () => { saveSellerResume(null); onExit?.(); };

  // ── Render ─────────────────────────────────────────────────────────────
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-2 text-xs text-muted">
        <span className="flex items-center gap-1"><Icon name="sparkles" size={14} className="text-brand-600" /> Seller assistant{mode ? ` · ${PATH_LABEL[mode === "help" ? "help" : "self"]}` : ""}</span>
        <button type="button" onClick={restart} className="hover:text-fg">Exit seller mode</button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {log.map((m, i) => (
          <div key={i} className={cn("max-w-[85%] whitespace-pre-line rounded-2xl px-3 py-2 text-sm", m.role === "user" ? "ml-auto bg-brand-600 text-white" : "bg-surface-2 text-fg")}>
            <Rich text={m.text} />
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-2 text-sm text-muted" role="status">
            <span className="h-2 w-2 animate-pulse rounded-full bg-brand-500" /> {busyLabel(node, step)}
          </div>
        )}
        {!busy && !published && understood && !["preview", "published", "details_summary"].includes(ui.type) && (
          <Understood key={JSON.stringify(understood)} details={understood}
            onSave={(fields) => send({ type: "edit_understood", fields }, { echo: "✏️ Corrected the details" })} />
        )}
        {!busy && !published && ui.type === "details_summary" && (
          <DetailsSummary key={JSON.stringify(ui.details)} ui={ui}
            onConfirm={() => send({ type: "confirm_details" }, { echo: "Details are correct" })}
            onSave={(fields) => send({ type: "edit_understood", fields }, { echo: "Updated the details" })} />
        )}
        {!busy && !published && isProposal && <Proposal ui={ui} onChoice={onChoice} />}
        {!busy && !published && ui.type === "preview" && step?.card && (
          <Preview card={step.card} options={ui.options || []} image={step.draft?.image} onEvent={(ev, echo) => send(ev, { echo })} onPublish={publish} />
        )}
        {published && (
          <div className="rounded-2xl border border-border bg-surface p-4 text-sm">
            <p className="font-semibold text-fg">Published!</p>
            <Link to={`/listings/${published.id}`} className="text-brand-600 hover:underline">View your listing</Link>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {!published && (
        <div className="space-y-2 border-t border-border p-3">
          {error && (
            <p role="alert" className="flex items-center justify-between gap-2 text-sm text-danger">
              <span>{error.message}</span>
              {error.retry && <Button size="sm" variant="secondary" onClick={error.retry}>Try again</Button>}
            </p>
          )}
          {!busy && <StepInput ui={freeText ? { ...ui, type: "free_text" } : ui} node={node} input={input} setInput={setInput} onChoice={onChoice} onAnswer={answer} onPhoto={onPhoto} onContact={onContact} field={step?.state?.pending_field} />}
        </div>
      )}
    </div>
  );
}

const toValue = (opt) => ({ new: "new", "like new": "like_new", good: "good", fair: "fair", poor: "poor" }[String(opt).toLowerCase()]);
const optionLabel = (node, opt) => {
  if (node === "choose_path") return PATH_LABEL[opt] || opt;
  if (node === "decide") return DECIDE_LABEL[opt] || opt;
  return conditionLabel(toValue(opt)) || opt;
};

/** Put `pick` into the answer, replacing an earlier pick from the same question. */
const pickInto = (text, group, pick) => {
  const parts = text.split(",").map((x) => x.trim()).filter((x) => x && !group.includes(x));
  return [...parts, pick].join(", ");
};

function StepInput({ ui, node, input, setInput, onChoice, onAnswer, onPhoto, onContact, field }) {
  if (ui.type === "choices") {
    const left = ui.attempts_left;
    return (
      <div className="space-y-2">
        {node === "decide" && ui.options?.includes("retry") && (
          <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Optional: more details for the retry (model, age, accessories)"
            className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm" aria-label="Extra details for retry" />
        )}
        <div className="flex flex-wrap gap-2" role="group" aria-label="Choose an option">
          {(ui.options || []).map((o) => (
            <Button key={o} size="sm" variant="secondary" onClick={() => onChoice(o)}>
              {optionLabel(node, o)}{o === "retry" && left != null ? ` (${left} left)` : ""}
            </Button>
          ))}
        </div>
        {(ui.allow_text || node === "clarify") && (
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onAnswer(input); }}>
            <input value={input} onChange={(e) => setInput(e.target.value)} aria-label="Your answer" placeholder={ui.placeholder || "Or type it…"}
              className="h-10 flex-1 rounded-lg border border-border bg-surface px-3 text-sm" />
            <Button type="submit" size="sm" disabled={!input.trim()}>Send</Button>
          </form>
        )}
      </div>
    );
  }
  if (ui.type === "free_text") {
    return (
      <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); onAnswer(input); }}>
        <textarea autoFocus rows={3} value={input} onChange={(e) => setInput(e.target.value)} aria-label="Describe your item"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); onAnswer(input); } }}
          placeholder={ui.placeholder || "Describe it in your own words, e.g. \"my bike honda 2 years old some scratch mumbai\""}
          className="w-full resize-none rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted">Brand, model, age, km/usage, condition, city: whatever you know.</span>
          <Button type="submit" size="sm" disabled={!input.trim()}>Send</Button>
        </div>
      </form>
    );
  }
  if (ui.type === "clarify") {
    // ADR 0003 §8.7: {type:"clarify", fields, choices:{field:[…]}} → answer{text} or skip.
    const choices = ui.choices || {};
    const fields = ui.fields?.length ? ui.fields : Object.keys(choices);
    const multi = fields.filter((f) => choices[f]?.length).length > 1; // two questions: chips fill the box, Send answers both
    return (
      <div className="space-y-2">
        {ui.ack && <p className="text-sm text-muted" data-clarify-ack>{ui.ack}</p>}
        {fields.filter((f) => choices[f]?.length).map((f) => (
          <div key={f} className="flex flex-wrap gap-2" role="group" aria-label={`Choose ${f}`}>
            {choices[f].map((c) => (
              <Button key={c} size="sm" variant="secondary" onClick={() => (multi ? setInput(pickInto(input, choices[f], String(c))) : onAnswer(String(c)))}>{c}</Button>
            ))}
          </div>
        ))}
        {ui.help && <HelpIdentify help={ui.help} onAnswer={onAnswer} onPhoto={onPhoto} />}
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onAnswer(input); }}>
          <input autoFocus value={input} onChange={(e) => setInput(e.target.value)} aria-label="Your answer" placeholder={fields.length > 1 ? "e.g. Shine, about 15,000 km" : "Type your answer…"}
            className="h-10 flex-1 rounded-lg border border-border bg-surface px-3 text-sm" />
          {/* ADR 0003 §10.5: required details are never skipped; "I don't know" asks the agent to help identify. */}
          {!ui.help && <Button type="button" variant="ghost" size="sm" onClick={() => onAnswer("I don't know", "Help me find it")}>Help me find it</Button>}
          <Button type="submit" size="sm" disabled={!input.trim()}>Send</Button>
        </form>
      </div>
    );
  }
  if (ui.type === "upload_photos") {
    return (
      <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-border p-4 text-sm text-muted hover:bg-surface-2">
        <Icon name="plus" size={16} /> Upload a photo (JPG/PNG, max 5 MB)
        <input type="file" accept="image/*" className="sr-only" aria-label="Upload photo" onChange={(e) => onPhoto(e.target.files?.[0])} />
      </label>
    );
  }
  if (ui.type === "contact_form") return <ContactForm onSave={onContact} />;
  if (ui.type === "text") {
    const skippable = field === "description" || field === "variant";
    return (
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onAnswer(input); }}>
        <input autoFocus value={input} onChange={(e) => setInput(e.target.value)} aria-label="Your answer" placeholder="Type your answer…"
          className="h-10 flex-1 rounded-lg border border-border bg-surface px-3 text-sm" />
        {skippable && <Button type="button" variant="ghost" size="sm" onClick={() => onAnswer("skip", "Skip")}>Skip</Button>}
        <Button type="submit" size="sm" disabled={!input.trim()}>Send</Button>
      </form>
    );
  }
  return null;
}

/** "Help me find it" (ADR 0003 §10.5): popular-model chips, where-to-look tips, or a photo. */
function HelpIdentify({ help, onAnswer, onPhoto }) {
  return (
    <div className="space-y-2 rounded-lg border border-border bg-surface-2 p-3 text-sm" data-help>
      {/* chips: [..] or {field: [..]} (Backend #233) */}
      {Object.entries(Array.isArray(help.chips) ? { model: help.chips } : help.chips || {}).filter(([, cs]) => cs?.length).map(([f, cs]) => (
        <div key={f} className="flex flex-wrap gap-2" role="group" aria-label={f === "model" ? "Popular models" : `Choose ${f}`}>
          {cs.map((c) => <Button key={c} size="sm" variant="secondary" onClick={() => onAnswer(String(c))}>{c}</Button>)}
        </div>
      ))}
      {Array.isArray(help.tips)
        ? help.tips.length > 0 && <ul className="list-disc pl-5 text-muted">{help.tips.map((t) => <li key={t}>{t}</li>)}</ul>
        : null /* a string tip is the same text as the reply bubble (Backend #233): don't repeat it */}
      {help.photo && (
        <label className="flex cursor-pointer items-center gap-2 text-brand-600 hover:underline">
          <Icon name="image" size={16} /> Upload a photo and I&apos;ll try to identify it
          <input type="file" accept="image/*" className="sr-only" aria-label="Upload photo to identify" onChange={(e) => onPhoto(e.target.files?.[0])} />
        </label>
      )}
    </div>
  );
}

const cap = (t) => String(t).charAt(0).toUpperCase() + String(t).slice(1);
const showValue = (v) => (Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? (v ? "Yes" : "No") : v == null ? "" : String(v));
/** Collected details before any research: the seller confirms or edits (ADR 0003 §10.5). Labels come from the server. */
function DetailsSummary({ ui, onConfirm, onSave }) {
  const details = ui.details || {};
  const labels = ui.labels || {};
  const missing = new Set(ui.missing || []);
  const keys = [...new Set([...(ui.required || []), ...(ui.nice_to_have || []), ...Object.keys(details)])].filter((k) => k !== "item_type");
  const label = (k) => labels[k] || k.replace(/_/g, " ");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => Object.fromEntries(keys.map((k) => [k, showValue(details[k])])));
  const save = () => {
    const fields = {};
    keys.forEach((k) => {
      const v = draft[k].trim();
      if (v !== showValue(details[k])) fields[k] = v === "" ? null : /^\d+$/.test(v) && /km|year|age|owners/.test(k) ? Number(v) : v;
    });
    setEditing(false);
    if (Object.keys(fields).length) onSave(fields);
  };
  return (
    <div className="rounded-2xl border border-brand-200 bg-surface p-4 shadow-card dark:border-brand-800" aria-label="Your item details" data-details-summary>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="font-semibold">Check your details{ui.item_type ? ` (${cap(labels[ui.item_type] || ui.item_type)})` : ""}</h3>
        {!editing && <Button size="sm" variant="ghost" onClick={() => setEditing(true)}><Icon name="edit" size={14} /> Edit</Button>}
      </div>
      <p className="mb-3 text-xs text-muted">I'll research the price using exactly these details.</p>
      {editing ? (
        <div className="grid gap-2 sm:grid-cols-2">
          {keys.map((k) => (
            <label key={k} className="text-xs text-muted">{label(k)}{ui.required?.includes(k) && " *"}
              <input value={draft[k]} onChange={(e) => setDraft((d) => ({ ...d, [k]: e.target.value }))} aria-label={label(k)}
                className="mt-1 h-9 w-full rounded-lg border border-border bg-surface px-2 text-sm text-fg" />
            </label>
          ))}
          <div className="flex gap-2 sm:col-span-2">
            <Button size="sm" onClick={save}>Save</Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
          </div>
        </div>
      ) : (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            {keys.filter((k) => showValue(details[k]) || missing.has(k)).map((k) => (
              <div key={k} className="contents" data-detail={k}>
                <dt className="text-muted">{label(k)}</dt>
                <dd className={missing.has(k) ? "text-danger" : ""}>{(k === "condition" ? conditionLabel(details[k]) : showValue(details[k])) || "Still needed"}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-3 flex gap-2">
            <Button size="sm" onClick={onConfirm} disabled={missing.size > 0}>Yes, find the price</Button>
            <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>Change something</Button>
          </div>
          {missing.size > 0 && <p className="mt-2 text-xs text-danger">Fill the missing details first.</p>}
        </>
      )}
    </div>
  );
}

function ContactForm({ onSave }) {
  const [consent, setConsent] = useState(false);
  const [phone, setPhone] = useState("");
  const [same, setSame] = useState(true);
  const [wa, setWa] = useState("");
  const [err, setErr] = useState("");
  const submit = (e) => {
    e.preventDefault();
    const p = normalizePhone(phone);
    if (!consent) return setErr("Tick the box to show your number to logged-in buyers.");
    if (!p) return setErr("Enter a 10-digit Indian mobile number.");
    const w = same ? p : wa.trim() ? normalizePhone(wa) : "";
    if (wa.trim() && !same && !w) return setErr("Enter a valid WhatsApp number, or leave it empty.");
    setErr("");
    onSave({ phone: p, whatsapp: w });
  };
  return (
    <form onSubmit={submit} className="space-y-2 text-sm" aria-label="Contact details">
      <label className="flex items-start gap-2"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1" />
        <span>Show my number to logged-in buyers (only after they click "Show number").</span></label>
      <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" placeholder="98765 43210" aria-label="Phone number" className="h-10 w-full rounded-lg border border-border bg-surface px-3" />
      <label className="flex items-center gap-2"><input type="checkbox" checked={same} onChange={(e) => setSame(e.target.checked)} /> Same number on WhatsApp</label>
      {!same && <input value={wa} onChange={(e) => setWa(e.target.value)} inputMode="tel" placeholder="WhatsApp number (optional)" aria-label="WhatsApp number" className="h-10 w-full rounded-lg border border-border bg-surface px-3" />}
      {err && <p role="alert" className="text-danger">{err}</p>}
      <Button type="submit" size="sm">Save contact</Button>
    </form>
  );
}

const isPrice = (v) => v != null && v !== "" && Number.isFinite(Number(v)) && Number(v) > 0;

function Proposal({ ui, onChoice }) {
  const hasPrice = isPrice(ui.suggested);
  return (
    <div className="overflow-hidden rounded-2xl border border-brand-200 bg-surface shadow-card dark:border-brand-800" aria-label="Price proposal">
      <div className="flex items-center justify-between bg-brand-50 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:bg-brand-900/30 dark:text-brand-300">
        <span className="flex items-center gap-1"><Icon name="sparkles" size={14} /> Price suggestion</span>
        {hasPrice && ui.confidence && ui.confidence !== "none" && <Badge tone={ui.confidence === "high" ? "success" : "brand"}>{ui.confidence} confidence</Badge>}
      </div>
      {PATH_BADGE[pathOf(ui)] && (
        <p className="flex items-center gap-1 border-b border-border px-4 py-1.5 text-xs text-muted" data-research-path={pathOf(ui)}>
          <Icon name={PATH_BADGE[pathOf(ui)].icon} size={12} /> {PATH_BADGE[pathOf(ui)].label}
        </p>
      )}
      <div className="p-4">
        {hasPrice ? (
          <>
            <p className="text-xs text-muted">Suggested price</p>
            <p className="text-3xl font-extrabold text-fg">{formatPrice(ui.suggested)}</p>
            {isPrice(ui.low) && isPrice(ui.high) && (
              <p className="mt-1 text-sm text-muted">Fair range: <strong className="text-fg">{formatPrice(ui.low)} – {formatPrice(ui.high)}</strong></p>
            )}
          </>
        ) : (
          <p className="text-base font-semibold text-fg" data-no-price>I couldn't find enough prices to suggest one yet.</p>
        )}
        {ui.reasons?.length > 0 && (
          <>
            <h4 className="mt-4 text-sm font-semibold text-fg">Why this price</h4>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-fg">
              {ui.reasons.slice(0, 5).map((r, i) => <li key={i}><Rich text={r} /></li>)}
            </ul>
          </>
        )}
        {ui.missing?.length > 0 && (
          <p className="mt-3 rounded-lg bg-surface-2 p-2 text-xs text-muted" role="note">
            <strong className="text-fg">Data was thin:</strong> {ui.missing.join("; ")}
          </p>
        )}
        {ui.sources?.length > 0 && (
          <>
            <h4 className="mt-4 text-sm font-semibold text-fg">Sources</h4>
            <ul className="mt-1 space-y-1 text-sm">
              {ui.sources.slice(0, 8).map((s, i) => {
                const href = sourceHref(s);
                const label = s.title || hostOf(href) || "Source";
                const seen = observedLabel(s.observed_at || s.date);
                const meta = [s.year, s.km != null && `${Number(s.km).toLocaleString("en-IN")} km`, s.condition && (conditionLabel(s.condition) || s.condition),
                  s.city, seen && `seen ${seen}`].filter(Boolean).join(" · ");
                return (
                  <li key={i} className="flex items-start gap-2" data-source-kind={s.kind}>
                    <Badge>{KIND[s.kind] || s.kind || "Web"}</Badge>
                    <span className="min-w-0 flex-1">
                      {href.startsWith("/") ? <Link to={href} className="block truncate text-brand-600 hover:underline">{label}</Link>
                        : /^https?:/.test(href) ? <a href={href} target="_blank" rel="noopener noreferrer" className="block truncate text-brand-600 hover:underline">{label}</a>
                          : <span className="block truncate">{label}</span>}
                      <span className="block truncate text-xs text-muted">{[s.source_name || hostOf(href), meta].filter(Boolean).join(" · ")}</span>
                    </span>
                    {s.price != null && <span className="shrink-0 text-muted">{formatPrice(s.price)}</span>}
                  </li>
                );
              })}
            </ul>
          </>
        )}
        {!ui.sources?.length && (
          <p className="mt-4 text-xs text-muted">{hasPrice ? "No comparable prices were found, so this is a rough estimate." : "No comparable prices were found."} Set your own price or retry with more details.</p>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          {(ui.options || []).map((o) => (
            <Button key={o} size="sm" variant={o === "approve" ? "primary" : "secondary"} onClick={() => onChoice(o)}>
              {o === "approve" ? "Approve" : o === "own" ? "Reject: set my own price" : `Reject: retry (${ui.attempts_left} left)`}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}

function Preview({ card, options, image, onEvent, onPublish }) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(card.title || "");
  const [desc, setDesc] = useState(card.description || "");
  const [showOriginal, setShowOriginal] = useState(false);
  const has = (o) => options.includes(o);
  const t = showOriginal ? card.original_title : card.title;
  const d = showOriginal ? card.original_description : card.description;
  const [saving, setSaving] = useState(false);
  // One LangGraph thread: resumes must run one after another, or an edit can be lost (Architect review).
  const saveEdit = async () => {
    setSaving(true);
    let ok = true;
    if (title.trim() !== card.title) ok = Boolean(await onEvent({ type: "edit", field: "title", text: title.trim() }, "✏️ Edited the title"));
    if (ok && desc.trim() !== card.description) ok = Boolean(await onEvent({ type: "edit", field: "description", text: desc.trim() }, "✏️ Edited the description"));
    setSaving(false);
    if (ok) setEditing(false);
  };
  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-surface shadow-card" aria-label="Ad preview">
      {image && <img src={mediaUrl(image)} alt="" className="aspect-[4/3] w-full object-cover" />}
      <div className="space-y-2 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xl font-extrabold text-fg">{formatPrice(card.price)}</span>
          {card.condition && <Badge>{conditionLabel(card.condition)}</Badge>}
          <Badge tone="brand">{card.text_source === "ai" ? "AI-polished, facts unchanged" : card.text_source === "edited" ? "Your edit" : "Your original text"}</Badge>
        </div>
        {editing ? (
          <div className="space-y-2">
            <input value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Ad title" className="h-10 w-full rounded-lg border border-border bg-surface px-3 text-sm" />
            <textarea value={desc} onChange={(e) => setDesc(e.target.value)} rows={6} aria-label="Ad description" className="w-full rounded-lg border border-border bg-surface p-3 text-sm" />
            <p className="text-xs text-muted">Don't type phone numbers here: they're hidden automatically. Buyers reach you via "Show number".</p>
            <div className="flex gap-2"><Button size="sm" onClick={saveEdit} disabled={saving}>{saving ? "Saving…" : "Save edit"}</Button><Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button></div>
          </div>
        ) : (
          <>
            <h3 className="font-semibold text-fg">{t}</h3>
            <p className="whitespace-pre-line text-sm text-muted">{d}</p>
            <p className="text-xs text-muted"><Icon name="pin" size={12} /> {card.location} · {card.category}</p>
            {card.ai_title && card.original_title && (
              <button type="button" className="text-xs text-brand-600 hover:underline" onClick={() => setShowOriginal((s) => !s)}>
                {showOriginal ? "Show the version that will be published" : "Show my original text"}
              </button>
            )}
          </>
        )}
        {!editing && (
          <div className="space-y-2 pt-2">
            <div className="grid grid-cols-2 gap-2" role="group" aria-label="Choose ad text">
              {has("use_ai_text") && <Button size="sm" variant="secondary" onClick={() => onEvent({ type: "use_ai_text" }, "Use AI text")}>Use AI text</Button>}
              {has("edit") && <Button size="sm" variant="secondary" onClick={() => { setTitle(card.title || ""); setDesc(card.description || ""); setEditing(true); }}>Edit</Button>}
              {has("keep_original") && <Button size="sm" variant="secondary" onClick={() => onEvent({ type: "keep_original" }, "Keep original")}>Keep original</Button>}
              {has("rewrite") ? <Button size="sm" variant="secondary" onClick={() => onEvent({ type: "rewrite" }, "Rewrite")}>Rewrite ({card.rewrites_left} left)</Button>
                : <Button size="sm" variant="secondary" disabled>No rewrites left</Button>}
            </div>
            {has("publish") && <Button className="w-full" onClick={onPublish}>Publish</Button>}
          </div>
        )}
      </div>
    </div>
  );
}

export default SellerAgentFlow;
