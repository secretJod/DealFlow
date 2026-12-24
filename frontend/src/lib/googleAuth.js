// Public OAuth client id (not a secret). Supplied by the client; empty until then.
export const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
// Dev/tests only: a mock "Continue with Google" when no client id is set.
export const GOOGLE_MOCK = !GOOGLE_CLIENT_ID && import.meta.env.VITE_GOOGLE_MOCK === "true";
