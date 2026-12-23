import axios from "axios";

// Single source for the backend URL. Set VITE_API_URL in frontend/.env (see .env.example).
// Empty string = same origin (production behind the gateway, #137); unset = local dev default.
export const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

const api = axios.create({ baseURL: API_URL });

// Resolve media paths returned by Django (e.g. "/media/x.jpg") to absolute URLs.
export const mediaUrl = (path) =>
  !path ? "" : /^https?:\/\//.test(path) ? path : `${API_URL}${path}`;

export default api;
