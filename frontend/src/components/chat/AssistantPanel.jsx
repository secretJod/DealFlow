import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { sendChat, listConversations, getMessages, chatErrorMessage } from "../../api/chat";
import { useAuth } from "../../context/AuthContext";
import { useAssistant } from "../../context/AssistantContext";
import SellerFlow from "../seller/SellerFlow";
import SellerAgentFlow from "../seller/SellerAgentFlow";
import { SELLER_MOCK } from "../../api/seller";
import { HELP_STEPS } from "../seller/steps";
import { timeAgo } from "../../lib/format";
import { cn } from "../../lib/cn";
import { Button, Icon, Skeleton } from "../ui";
import BotMessage from "./BotMessage";
import GoogleSignInButton from "../GoogleSignInButton";

const CONVO_KEY = "df-conversation";
const SUGGESTIONS = ["Find me a road bike under ₹15,000 in Pune", "What should I price my 2-year-old iPhone at?", "What's your return policy?"];
const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

const readConvo = () => { try { return localStorage.getItem(CONVO_KEY); } catch { return null; } };
const writeConvo = (id) => { try { if (id) localStorage.setItem(CONVO_KEY, id); else localStorage.removeItem(CONVO_KEY); } catch { /* ignore */ } };

function AssistantPanel() {
  const { open, closeAssistant, draft, setDraft, sellerMode, setSellerMode, sellerSession } = useAssistant();
  const { isAuthenticated, logout } = useAuth();
  const location = useLocation();
  const panelRef = useRef(null);
  const inputRef = useRef(null);
  const scrollRef = useRef(null);

  const [conversationId, setConversationId] = useState(readConvo);
  const [messages, setMessages] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [historyAvailable, setHistoryAvailable] = useState(true);
  const [view, setView] = useState("chat"); // "chat" | "history"
  const [sending, setSending] = useState(false);
  const [loadingThread, setLoadingThread] = useState(false);
  const [loadingList, setLoadingList] = useState(false);
  const loadedRef = useRef(null); // conversation id whose messages are on screen

  // ── Focus management: trap while open, restore on close, Esc closes ──
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement;
    requestAnimationFrame(() => (inputRef.current || panelRef.current)?.focus());
    const onKey = (e) => {
      if (e.key === "Escape") return closeAssistant();
      if (e.key !== "Tab" || !panelRef.current) return;
      const items = [...panelRef.current.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); previous?.focus?.(); };
  }, [open, closeAssistant]);

  // Close on route change on small screens (citation links navigate).
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname);
    if (open && window.matchMedia("(max-width: 639px)").matches) closeAssistant();
  }

  const refreshList = useCallback(async () => {
    setLoadingList(true);
    try {
      setConversations(await listConversations());
      setHistoryAvailable(true);
    } catch (err) {
      if (err.response?.status === 401) logout();
      setHistoryAvailable(false); // endpoint not deployed yet (#68) → hide history
    } finally {
      setLoadingList(false);
    }
  }, [logout]);

  // Load the conversation list when opened (logged in only).
  useEffect(() => {
    if (open && isAuthenticated) refreshList();
  }, [open, isAuthenticated, refreshList]);

  // Resume the active conversation the first time it's needed.
  useEffect(() => {
    if (!open || !isAuthenticated || !conversationId || loadedRef.current === conversationId) return;
    let cancelled = false;
    setLoadingThread(true);
    getMessages(conversationId)
      .then((rows) => { if (!cancelled) { setMessages(rows); loadedRef.current = conversationId; } })
      .catch(() => { if (!cancelled) { setMessages([]); setConversationId(null); writeConvo(null); loadedRef.current = null; } })
      .finally(() => !cancelled && setLoadingThread(false));
    return () => { cancelled = true; };
  }, [open, isAuthenticated, conversationId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  const startNew = () => {
    setConversationId(null);
    writeConvo(null);
    loadedRef.current = null;
    setMessages([]);
    setView("chat");
    requestAnimationFrame(() => inputRef.current?.focus());
  };

  const openConversation = (id) => {
    if (id !== conversationId) {
      loadedRef.current = null;
      setMessages([]);
      setConversationId(id);
      writeConvo(id);
    }
    setView("chat");
  };

  const send = async (text) => {
    const message = (text ?? draft).trim();
    if (!message || sending) return;
    setDraft("");
    setMessages((m) => [...m, { sender: "user", text: message }]);
    setSending(true);
    try {
      const data = await sendChat(message, conversationId);
      setMessages((m) => [...m, { sender: "bot", text: data.reply || "I couldn't find an answer to that. Could you rephrase it?", listings: data.listings || [] }]);
      if (data.conversation_id && data.conversation_id !== conversationId) {
        loadedRef.current = data.conversation_id;
        setConversationId(data.conversation_id);
        writeConvo(data.conversation_id);
      }
      if (historyAvailable) refreshList();
    } catch (err) {
      if (err.response?.status === 401) logout();
      setMessages((m) => [...m, { sender: "bot", text: chatErrorMessage(err), error: true }]);
    } finally {
      setSending(false);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50" role="presentation">
      <div className="absolute inset-0 bg-slate-950/40 animate-fade-in" onClick={closeAssistant} aria-hidden="true" />
      <aside
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="assistant-title"
        tabIndex={-1}
        className="absolute inset-y-0 right-0 flex w-full flex-col bg-surface shadow-overlay animate-slide-in-right sm:max-w-md sm:border-l sm:border-border"
      >
        {/* Header */}
        <header className="flex items-center gap-2 border-b border-border px-4 py-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-white">
            <Icon name="sparkles" size={18} />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="assistant-title" className="font-semibold leading-tight text-fg">DealFlow Assistant</h2>
            <p className="text-xs text-muted">Finds deals · suggests prices · answers questions</p>
          </div>
          {isAuthenticated && historyAvailable && (
            <button type="button" onClick={() => setView((v) => (v === "history" ? "chat" : "history"))} aria-pressed={view === "history"}
              aria-label={view === "history" ? "Back to chat" : "Conversation history"} title="Conversation history"
              className={cn("rounded-lg p-2 hover:bg-surface-2", view === "history" ? "text-brand-600 dark:text-brand-400" : "text-muted hover:text-fg")}>
              <Icon name="history" />
            </button>
          )}
          {isAuthenticated && (
            <button type="button" onClick={startNew} aria-label="New chat" title="New chat" className="rounded-lg p-2 text-muted hover:bg-surface-2 hover:text-fg">
              <Icon name="plus" />
            </button>
          )}
          <button type="button" onClick={closeAssistant} aria-label="Close assistant" className="rounded-lg p-2 text-muted hover:bg-surface-2 hover:text-fg">
            <Icon name="x" />
          </button>
        </header>

        {!isAuthenticated ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-4 p-8 text-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-50 text-brand-600 dark:bg-brand-900/40 dark:text-brand-300"><Icon name="chat" size={26} /></span>
            <div>
              <p className="text-lg font-semibold text-fg">Sign in to chat</p>
              <p className="mt-1 text-sm text-muted">The assistant keeps your conversations private to your account.</p>
            </div>
            <GoogleSignInButton />
          </div>
        ) : sellerMode && !SELLER_MOCK ? (
          <SellerAgentFlow key={sellerSession} mode={sellerMode === "help" ? "help" : "build"} onExit={() => setSellerMode(null)} />
        ) : sellerMode === "build" ? (
          <SellerFlow key={sellerSession} onExit={() => setSellerMode(null)} intro="Hi! I'll ask a few quick questions, one at a time, then show you a preview. Nothing goes live until you click Publish." />
        ) : sellerMode === "help" ? (
          <SellerFlow key={sellerSession} steps={HELP_STEPS} onExit={() => setSellerMode(null)} intro="Hi! Describe your item and I'll research similar DealFlow listings and live market prices to suggest a fair price. You decide: approve it, or set your own." />
        ) : view === "history" ? (
          <nav aria-label="Past conversations" className="flex-1 overflow-y-auto p-2">
            {loadingList && conversations.length === 0 && [0, 1, 2].map((i) => <Skeleton key={i} className="m-2 h-14" />)}
            {!loadingList && conversations.length === 0 && <p className="p-6 text-center text-sm text-muted">No past conversations yet.</p>}
            <ul>
              {conversations.map((c) => (
                <li key={c.id}>
                  <button type="button" onClick={() => openConversation(c.id)} aria-current={c.id === conversationId ? "true" : undefined}
                    className={cn("w-full rounded-lg px-3 py-3 text-left hover:bg-surface-2", c.id === conversationId && "bg-brand-50 dark:bg-brand-900/30")}>
                    <p className="truncate text-sm font-medium text-fg">{c.title || "Untitled chat"}</p>
                    {c.last_message && <p className="truncate text-xs text-muted">{c.last_message}</p>}
                    <p className="mt-0.5 text-[11px] text-muted">{timeAgo(c.updated_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
          </nav>
        ) : (
          <>
            {/* Messages */}
            <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-5" aria-live="polite" aria-relevant="additions">
              {loadingThread && (
                <div className="space-y-3" aria-label="Loading conversation">
                  <Skeleton className="ml-auto h-10 w-2/3 rounded-2xl" />
                  <Skeleton className="h-20 w-4/5 rounded-2xl" />
                </div>
              )}
              {!loadingThread && messages.length === 0 && (
                <div className="pt-6 text-center">
                  <p className="text-lg font-semibold text-fg">Hi! How can I help?</p>
                  <p className="mt-1 text-sm text-muted">Ask me to find something, price an item, or explain how DealFlow works.</p>
                  <div className="mt-5 flex flex-col gap-2">
                    {SUGGESTIONS.map((s) => (
                      <button key={s} type="button" onClick={() => send(s)}
                        className="rounded-xl border border-border px-4 py-2.5 text-left text-sm text-fg hover:border-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/30">
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {messages.map((m, i) => (
                <div key={m.id ?? i} className={cn("flex", m.sender === "user" ? "justify-end" : "justify-start")}>
                  {m.sender === "user" ? (
                    <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-md bg-brand-600 px-4 py-3 text-sm text-white">{m.text}</p>
                  ) : (
                    <BotMessage text={m.text} listings={m.listings} error={m.error} onNavigate={() => window.matchMedia("(max-width: 639px)").matches && closeAssistant()} />
                  )}
                </div>
              ))}
              {sending && (
                <div className="flex justify-start" role="status" aria-label="Assistant is typing">
                  <div className="flex gap-1 rounded-2xl rounded-tl-md bg-surface-2 px-4 py-4">
                    {[0, 150, 300].map((d) => (
                      <span key={d} className="h-2 w-2 animate-bounce rounded-full bg-muted" style={{ animationDelay: `${d}ms` }} />
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Composer */}
            <form onSubmit={(e) => { e.preventDefault(); send(); }} className="border-t border-border p-3">
              <div className="flex items-end gap-2 rounded-2xl border border-border bg-surface px-3 py-2 focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/30">
                <label htmlFor="assistant-input" className="sr-only">Message the assistant</label>
                <textarea
                  id="assistant-input"
                  ref={inputRef}
                  rows={1}
                  maxLength={2000}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
                  placeholder="Ask about a product, price or policy…"
                  className="max-h-32 min-h-[1.5rem] flex-1 resize-none bg-transparent py-1.5 text-sm text-fg placeholder:text-muted/80 focus:outline-none"
                />
                <Button type="submit" size="icon" disabled={!draft.trim() || sending} aria-label="Send message" className="h-9 w-9 shrink-0 rounded-xl">
                  <Icon name="send" size={16} />
                </Button>
              </div>
              <p className="mt-2 px-1 text-[11px] text-muted">
                AI can make mistakes. Check listing details before you buy. <Link to="/" onClick={closeAssistant} className="underline">Browse all</Link>
              </p>
            </form>
          </>
        )}
      </aside>
    </div>
  );
}

export default AssistantPanel;
