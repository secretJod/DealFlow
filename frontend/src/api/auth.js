import api from "./client";

/** POST /api/token/ → access token */
export async function obtainToken(username, password) {
  const { data } = await api.post("/api/token/", { username, password });
  return data.access;
}

/** POST /api/register/. Email is sent for when the backend stores it (seller contact). */
export async function register({ username, password, email }) {
  await api.post("/api/register/", { username, password, ...(email ? { email } : {}) });
}
