import api from "./client";

// Chat + conversation endpoints (ADR 0002 §1, #22). All require the user's JWT.
const auth = () => {
  const token = localStorage.getItem("access_token");
  return token ? { headers: { Authorization: `Bearer ${token}` } } : {};
};



/** POST /api/ai/chat/ → { conversation_id, reply, intent, listings[] } */
export async function sendChat(message, conversationId) {
  const body = { message };
  if (conversationId) body.conversation_id = conversationId;
  const { data } = await api.post("/api/ai/chat/", body, auth());
  return data;
}

/** GET /api/conversations/ → [{ id, title, updated_at, last_message }], newest first */
export async function listConversations({ signal } = {}) {
  const { data } = await api.get("/api/conversations/", { ...auth(), signal });
  return Array.isArray(data) ? data : data.results ?? [];
}

/** GET /api/conversations/<id>/messages/ → chat bubbles, oldest first */
export async function getMessages(conversationId, { signal } = {}) {
  const { data } = await api.get(
    `/api/conversations/${encodeURIComponent(conversationId)}/messages/`,
    { ...auth(), signal },
  );
  const rows = Array.isArray(data) ? data : data.results ?? [];
  return rows.map((m) => ({
    id: m.id,
    sender: m.role === "user" ? "user" : "bot",
    text: m.content,
    listings: m.listings || [],
  }));
}

/** Friendly text for a failed chat request (ADR 0002 errors, DRF throttling, #75 reply). */
export function chatErrorMessage(err) {
  const res = err?.response;
  if (!res) return "I can't reach the server right now. Check your connection and try again.";
  if (res.status === 401) return "Your session has expired. Please log in again to keep chatting.";
  if (res.status === 429) {
    const wait = Number(res.headers?.["retry-after"]);
    return `You're sending messages too fast. Please wait ${wait > 0 ? `${wait} seconds` : "a moment"} and try again.`;
  }
  return res.data?.reply || res.data?.error?.message || res.data?.detail || "Something went wrong on my side. Please try again.";
}
