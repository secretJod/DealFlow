import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { getAccessToken, onAccessToken } from "../api/client";
import { googleSignIn, logoutSession, restoreSession } from "../api/auth";

// ADR 0004: session = in-memory access token + httpOnly refresh cookie.
// Nothing auth-related is written to localStorage.
const AuthContext = createContext(null);

/** SimpleJWT access tokens carry user_id; decode without verifying (display only). */
function decode(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload && typeof payload === "object" ? payload : null;
  } catch {
    return null;
  }
}

// Pre-ADR-0004 builds kept the JWT in localStorage: wipe it once so no token lingers.
try {
  localStorage.removeItem("access_token");
  localStorage.removeItem("df-username");
} catch {
  /* storage unavailable */
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(getAccessToken);
  const [user, setUser] = useState(null);
  // "loading" until the silent refresh on app load settles.
  const [status, setStatus] = useState("loading");

  // Mirror the token store (login, interceptor refresh, failed refresh, logout).
  useEffect(
    () =>
      onAccessToken((t) => {
        setToken(t);
        if (!t) setUser(null);
      }),
    [],
  );

  // Restore the session from the refresh cookie on load.
  useEffect(() => {
    let alive = true;
    restoreSession().then((data) => {
      if (!alive) return;
      if (data?.user) setUser(data.user);
      setStatus("ready");
    });
    return () => {
      alive = false;
    };
  }, []);

  const loginWithGoogle = useCallback(async (credential) => {
    const data = await googleSignIn(credential);
    setUser(data.user || null);
    return data.user;
  }, []);

  const logout = useCallback(() => logoutSession(), []);

  const value = useMemo(() => {
    const claims = token ? decode(token) : null;
    return {
      isAuthenticated: Boolean(token),
      loading: status === "loading",
      user,
      userId: user?.id ?? claims?.user_id ?? null,
      username: user?.username || user?.email || null,
      loginWithGoogle,
      logout,
    };
  }, [token, user, status, loginWithGoogle, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
