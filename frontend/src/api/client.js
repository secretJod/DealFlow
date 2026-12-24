import axios from "axios";

// Single source for the backend URL. Set VITE_API_URL in frontend/.env (see .env.example).
// Empty string = same origin (production behind the gateway, #137); unset = local dev default.
export const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

// ADR 0004: the access token lives IN MEMORY only (never localStorage). The refresh
// token is an httpOnly cookie scoped to /api/auth/, so every request sends credentials.
const api = axios.create({ baseURL: API_URL, withCredentials: true });

let accessToken = null;
const listeners = new Set();

export const getAccessToken = () => accessToken;
export function setAccessToken(token) {
  accessToken = token || null;
  listeners.forEach((fn) => fn(accessToken));
}
/** Subscribe to token changes (login, refresh, logout, failed refresh). Returns unsubscribe. */
export function onAccessToken(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

api.interceptors.request.use((config) => {
  if (accessToken && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

// One refresh at a time: parallel 401s all wait on the same promise.
let refreshing = null;
/** POST /api/auth/refresh/ (cookie) → { access, user? }. Rotates the refresh cookie. */
export function refreshAccess() {
  if (!refreshing) {
    refreshing = api
      .post("/api/auth/refresh/", {}, { _noRetry: true })
      .then(({ data }) => {
        setAccessToken(data.access);
        return data;
      })
      .catch((err) => {
        setAccessToken(null);
        throw err;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

const isAuthCall = (url = "") => url.includes("/api/auth/");

api.interceptors.response.use(undefined, async (error) => {
  const { config, response } = error;
  if (response?.status !== 401 || !config || config._noRetry || config._retried || isAuthCall(config.url)) {
    throw error;
  }
  config._retried = true;
  try {
    await refreshAccess();
  } catch {
    throw error; // session is gone; callers see the original 401
  }
  config.headers.Authorization = `Bearer ${accessToken}`;
  return api(config);
});

// Resolve media paths returned by Django (e.g. "/media/x.jpg") to absolute URLs.
export const mediaUrl = (path) =>
  !path ? "" : /^(https?:|data:|blob:)/.test(path) ? path : `${API_URL}${path}`;

export default api;
