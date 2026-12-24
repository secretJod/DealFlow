# Auth API (v2): Google Sign-In

> Replaces `POST /api/register/`, `POST /api/token/` and `POST /api/token/refresh/` from the [baseline](README.md). Those now return **404**.
> Flow, cookie rules and setup: [`Docs/auth/google-sign-in.md`](../auth/google-sign-in.md). Design: ADR 0004.
> Status codes marked † should be confirmed against the Backend PR once it lands. QA's tests are the final word.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/auth/google/` | none (throttled) | Exchange a Google ID token for our access token + refresh cookie |
| POST | `/api/auth/refresh/` | refresh cookie (throttled) | Rotate the refresh token and return a new access token |
| POST | `/api/auth/logout/` | refresh cookie | Blacklist the refresh token and clear the cookie |
| POST | `/api/register/` · `/api/token/` | — | **Removed → 404** |

All other endpoints keep `Authorization: Bearer <access>`. The access token lasts **15 min**.

**The refresh cookie.** It's `httpOnly`, `Secure` (except when `DEBUG`), `SameSite=Lax` and `Path=/api/auth/`, and lasts 7 days. Browsers send it only to `/api/auth/*`. Cross-origin calls need `withCredentials: true`, and the origin must be `PUBLIC_ORIGIN` or `http://localhost:5173`.

## `POST /api/auth/google/`
```json
{ "credential": "<Google ID token from the GIS button>" }
```
| Status | Body |
|---|---|
| 200 | `{"access": "<jwt>", "user": {"id": 7, "username": "…", "email": "a@example.com", …}}` + `Set-Cookie: refresh=…; HttpOnly; Path=/api/auth/; SameSite=Lax; Secure` |
| 400 † | `credential` missing |
| 401 | Invalid token: bad signature, wrong `aud`, wrong `iss`, expired, or `email_verified=false` |
| 429 | Throttled |

The user is found by **verified email**. If none exists, one is created. An existing account with the same email is linked, not duplicated. The **body never contains the refresh token**.

## `POST /api/auth/refresh/`
No body. The refresh cookie is sent automatically.
| Status | Body |
|---|---|
| 200 | `{"access": "<jwt>"}` + `Set-Cookie` with a **new** refresh token (rotation) |
| 401 | No cookie, an expired one, or a **reused/blacklisted** one (an old token after rotation, or after logout) |
| 429 | Throttled |

## `POST /api/auth/logout/`
No body. It blacklists the cookie's refresh token and clears the cookie (`Max-Age=0`, same `Path`).
| Status | Body |
|---|---|
| 200/205 † | Logged out. Calling `/api/auth/refresh/` afterwards → 401. |

The access token in memory remains valid until it expires (≤15 min). The frontend discards it on logout.

## Postman
Folder **Auth (Google)** in [`DealFlow-baseline.postman_collection.json`](../postman/DealFlow-baseline.postman_collection.json). Postman can't click the Google button, so paste a real ID token into the `googleIdToken` environment variable. One way to get it: sign in on localhost:5173 and copy the `credential` from the Network tab request to `/api/auth/google/`. ID tokens expire after about 1 hour. Without one, only the negative cases (400/401/404) run meaningfully.
