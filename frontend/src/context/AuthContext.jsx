import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

// Single source of truth for the session. Token lives in localStorage
// ("access_token", unchanged) so existing API helpers keep working.
const AuthContext = createContext(null);
const TOKEN_KEY = "access_token";
const USER_KEY = "df-username";

const read = (k) => {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
};

/** SimpleJWT access tokens carry user_id and exp; decode without verifying (display only). */
function decode(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload && typeof payload === "object" ? payload : null;
  } catch {
    return null;
  }
}

/** Drop tokens that are already expired (checked when read, not during render). */
function readToken() {
  const t = read(TOKEN_KEY);
  const exp = t ? decode(t)?.exp : null;
  return exp && exp * 1000 < Date.now() ? null : t;
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(readToken);
  const [username, setUsername] = useState(() => read(USER_KEY));

  // Another tab logged in/out.
  useEffect(() => {
    const onStorage = (e) => {
      if (e.key === TOKEN_KEY || e.key === null) setToken(readToken());
      if (e.key === USER_KEY || e.key === null) setUsername(read(USER_KEY));
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const login = useCallback((access, name) => {
    localStorage.setItem(TOKEN_KEY, access);
    if (name) localStorage.setItem(USER_KEY, name);
    setToken(access);
    setUsername(name || null);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setToken(null);
    setUsername(null);
  }, []);

  const value = useMemo(() => {
    const claims = token ? decode(token) : null;
    return {
      token,
      isAuthenticated: Boolean(token),
      userId: claims?.user_id ?? null,
      username,
      login,
      logout,
    };
  }, [token, username, login, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
