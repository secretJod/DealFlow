import { useState, useEffect, useRef, useCallback } from "react";
import api from "./api/client";
import BotMessage from "./chat/BotMessage";
import ListingModal from "./chat/ListingModal";

function ChatRoom() {
  const [messages, setMessages] = useState([
    {
      sender: "bot",
      text: "Hello! I'm your DealFlow Assistant. I can help you find products to buy or suggest prices for items you want to sell. What can I do for you today?",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [openListingId, setOpenListingId] = useState(null);
  const scrollRef = useRef(null);
  const closeListing = useCallback(() => setOpenListingId(null), []);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, loading]);

  const handleSend = async () => {
    if (!input.trim() || loading) return;

    const userMessage = input;
    setMessages((prev) => [...prev, { sender: "user", text: userMessage }]);
    setInput("");
    setLoading(true);

    try {
      // /api/ai/chat requires the user's JWT (ADR 0002 §1, #62).
      const token = localStorage.getItem("access_token");
      const response = await api.post(
        "/api/ai/chat/",
        { message: userMessage },
        token ? { headers: { Authorization: `Bearer ${token}` } } : {},
      );

      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text:
            response.data.reply ||
            "I processed that, but had no specific answer.",
          listings: response.data.listings || [],
        },
      ]);
    } catch (err) {
      // ADR 0002 error body: { error: { code, message, request_id } }
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text:
            (err.response?.status === 401 ? "Please log in to chat with the assistant." : null) ||
            err.response?.data?.reply || // friendly retry text on 502/503/504 (#75)
            err.response?.data?.error?.message ||
            err.response?.data?.detail ||
            "I'm having trouble connecting to my brain. Please make sure the backend is running!",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto mt-10 p-4">
      <div className="bg-white rounded-2xl shadow-xl overflow-hidden flex flex-col h-[75vh] border border-gray-200">
        {/* Chat Header */}
        <div className="bg-teal-900 p-5 text-white flex justify-between items-center">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-teal-700 rounded-full flex items-center justify-center text-xl">
              🤖
            </div>
            <div>
              <h2 className="font-bold text-lg">Intelligent Assistant</h2>
              <p className="text-xs text-teal-200">Online | Powered by AI</p>
            </div>
          </div>
        </div>

        {/* Messages Container */}
        <div
          ref={scrollRef}
          className="flex-1 overflow-y-auto p-6 space-y-4 bg-slate-50 scroll-smooth"
        >
          {messages.map((msg, index) => (
            <div
              key={index}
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

          {/* Typing Indicator */}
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
            className={`${loading ? "bg-gray-400" : "bg-teal-900 hover:bg-teal-800"} text-white w-12 h-12 rounded-full flex items-center justify-center shadow-md transition-all active:scale-95`}
          >
            {loading ? "..." : "➤"}
          </button>
        </div>
      </div>
      {openListingId !== null && (
        <ListingModal key={openListingId} id={openListingId} onClose={closeListing} />
      )}
    </div>
  );
}

export default ChatRoom;
