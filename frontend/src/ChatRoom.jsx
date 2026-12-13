import { useState, useEffect, useRef, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { sendChat, listConversations, getMessages, isLoggedIn } from "./api/chat";
import BotMessage from "./chat/BotMessage";
import ListingModal from "./chat/ListingModal";
import ConversationList from "./chat/ConversationList";

const GREETING = {
  sender: "bot",
  text: "Hello! I'm your DealFlow Assistant. I can help you find products to buy or suggest prices for items you want to sell. What can I do for you today?",
};

function ChatRoom() {
  // The open conversation lives in the URL (?c=<uuid>) so refresh / links resume it.
  const [searchParams, setSearchParams] = useSearchParams();
  const conversationId = searchParams.get("c");

  const [messages, setMessages] = useState([GREETING]);
  const [conversations, setConversations] = useState([]);
  // null = unknown, false = backend has no conversation API yet (or logged out) → hide sidebar
  const [historyAvailable, setHistoryAvailable] = useState(null);
  const [historyError, setHistoryError] = useState("");
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [openListingId, setOpenListingId] = useState(null);
  const scrollRef = useRef(null);
  // Set when *we* just created the conversation, so we don't re-fetch what's on screen.
  const justCreatedRef = useRef(null);
  const closeListing = useCallback(() => setOpenListingId(null), []);

  const refreshConversations = useCallback(async (signal) => {
    if (!isLoggedIn()) {
      setHistoryAvailable(false);
      return;
    }
    try {
      setConversations(await listConversations({ signal }));
      setHistoryAvailable(true);
    } catch (err) {
      if (err.name === "CanceledError") return;
      // 404 → endpoint not deployed yet; 401 → token expired. Either way, chat still works.
      setHistoryAvailable(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    refreshConversations(controller.signal);
    return () => controller.abort();
  }, [refreshConversations]);

  // Load the selected conversation's messages (resume).
  useEffect(() => {
    if (!conversationId) {
      setMessages([GREETING]);
      return;
    }
    if (justCreatedRef.current === conversationId) return;
    const controller = new AbortController();
    setLoading(true);
    setHistoryError("");
    getMessages(conversationId, { signal: controller.signal })
      .then((rows) => setMessages(rows.length ? rows : [GREETING]))
      .catch((err) => {
        if (err.name === "CanceledError") return;
        setMessages([GREETING]);
        setHistoryError(
          err.response?.status === 404
            ? "That conversation wasn't found. Starting a new chat."
            : "Couldn't load that conversation. Please try again.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [conversationId]);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, loading]);

  const selectConversation = (id) => {
    justCreatedRef.current = null;
    setSearchParams(id ? { c: id } : {});
  };

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const userMessage = input.trim();
    setMessages((prev) => [...prev, { sender: "user", text: userMessage }]);
    setInput("");
    setLoading(true);
    setHistoryError("");

    try {
      const data = await sendChat(userMessage, conversationId);
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: data.reply || "I processed that, but had no specific answer.",
          listings: data.listings || [],
        },
      ]);
      if (data.conversation_id && data.conversation_id !== conversationId) {
        justCreatedRef.current = data.conversation_id;
        setSearchParams({ c: data.conversation_id }, { replace: true });
      }
      if (historyAvailable) refreshConversations();
    } catch (err) {
      const status = err.response?.status;
      const text =
        status === 401
          ? "Please log in to chat with the assistant."
          : status === 429
            ? `You're sending messages too fast. Please wait ${
                Number(err.response.headers?.["retry-after"]) > 0
                  ? `${Number(err.response.headers["retry-after"])} seconds`
                  : "a moment"
              } and try again.`
            : err.response?.data?.reply || // friendly retry text on 502/503/504 (#75)
              err.response?.data?.error?.message ||
              err.response?.data?.detail ||
              "I'm having trouble connecting to my brain. Please make sure the backend is running!";
      setMessages((prev) => [...prev, { sender: "bot", text }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto mt-10 p-4">
      <div className="bg-white rounded-2xl shadow-xl overflow-hidden flex flex-col md:flex-row h-[75vh] border border-gray-200">
        {historyAvailable && (
          <ConversationList
            conversations={conversations}
            activeId={conversationId}
            onSelect={selectConversation}
            onNew={() => selectConversation(null)}
          />
        )}

        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          {/* Chat Header */}
          <div className="bg-teal-900 p-5 text-white flex justify-between items-center">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-teal-700 rounded-full flex items-center justify-center text-xl">🤖</div>
              <div>
                <h2 className="font-bold text-lg">Intelligent Assistant</h2>
                <p className="text-xs text-teal-200">Online | Powered by AI</p>
              </div>
            </div>
          </div>

          {/* Messages */}
          <div ref={scrollRef} className="flex-1 overflow-y-auto p-6 space-y-4 bg-slate-50 scroll-smooth">
            {historyError && (
              <p className="text-center text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
                {historyError}
              </p>
            )}
            {messages.map((msg, index) => (
              <div
                key={msg.id ?? index}
                className={`flex ${msg.sender === "user" ? "justify-end" : "justify-start"}`}
              >
                {msg.sender === "user" ? (
                  <div className="max-w-[75%] p-4 rounded-2xl rounded-tr-none shadow-sm text-sm bg-teal-900 text-white">
                    <p className="whitespace-pre-wrap">{msg.text}</p>
                  </div>
                ) : (
                  <BotMessage text={msg.text} listings={msg.listings} onOpenListing={setOpenListingId} />
                )}
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="bg-white border border-gray-100 p-4 rounded-2xl rounded-tl-none shadow-sm">
                  <div className="flex gap-1">
                    <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce"></span>
                    <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:0.2s]"></span>
                    <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:0.4s]"></span>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Input Bar */}
          <div className="p-4 bg-white border-t flex gap-3">
            <input
              type="text"
              maxLength={2000}
              aria-label="Message"
              className="flex-1 bg-gray-100 rounded-full px-6 py-3 outline-none focus:ring-2 focus:ring-teal-900 transition-all"
              placeholder={loading ? "Thinking..." : "Type your message..."}
              value={input}
              disabled={loading}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSend()}
            />
            <button
              onClick={handleSend}
              disabled={loading}
              aria-label="Send"
              className={`${loading ? "bg-gray-400" : "bg-teal-900 hover:bg-teal-800"} text-white w-12 h-12 rounded-full flex items-center justify-center shadow-md transition-all active:scale-95`}
            >
              {loading ? "..." : "➤"}
            </button>
          </div>
        </div>
      </div>
      {openListingId !== null && (
        <ListingModal key={openListingId} id={openListingId} onClose={closeListing} />
      )}
    </div>
  );
}

export default ChatRoom;
