import api, { refreshAccess, setAccessToken } from "./client";

// ADR 0004: Google Sign-In is the only login. Username/password login and register are gone.

/** POST /api/auth/google/ {credential} → { access, user }. Sets the refresh cookie. */
export async function googleSignIn(credential) {
  const { data } = await api.post("/api/auth/google/", { credential });
  setAccessToken(data.access);
  return data;
}

/** Silent session restore on app load: uses the refresh cookie. Resolves null when signed out. */
export async function restoreSession() {
  try {
    return await refreshAccess();
  } catch {
    return null;
  }
}

/** POST /api/auth/logout/ blacklists the refresh token and clears the cookie. */
export async function logoutSession() {
  try {
    await api.post("/api/auth/logout/");
  } catch {
    /* already signed out server-side; clear locally anyway */
  } finally {
    setAccessToken(null);
  }
}
