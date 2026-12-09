import api from "./client";

// Chat + conversation endpoints (ADR 0002 §1, #22). All require the user's JWT.
const auth = () => {
  const token = localStorage.getItem("access_token");
  return token ? { headers: { Authorization: `Bearer ${token}` } } : {};
};

export const isLoggedIn = () => Boolean(localStorage.getItem("access_token"));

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
