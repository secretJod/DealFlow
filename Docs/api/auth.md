# Auth API: Google Sign-In (ADR 0004, #147)

> Flow, sequence diagram and Google Cloud setup: [`Docs/auth/google-sign-in.md`](../auth/google-sign-in.md). Design: ADR 0004.

Password login and register are **removed** (`/api/token/`, `/api/token/refresh/` and `/api/register/` now return 404). Django admin keeps its own staff password login at `/admin/`.

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/api/auth/google/` | `{credential: "<Google ID token>"}` | 200 `{access, user:{id,username,email,name,picture}, created}` + `Set-Cookie: df_refresh` |
| POST | `/api/auth/refresh/` | none (cookie) | 200 `{access, user}` + a **rotated** `df_refresh` cookie |
| POST | `/api/auth/logout/` | none (cookie) | 204; the refresh token is blacklisted and the cookie cleared |

**Errors:** `{error:{code,message}}`.
- 400 `missing_credential`.
- 401 `invalid_token` (bad signature, wrong `aud`/`iss`, expired, or `GOOGLE_CLIENT_ID` not set).
- 401 `email_unverified`.
- 403 `account_disabled`.
- 401 `no_session` / `invalid_session` on refresh; the cookie is cleared.
- 429 when throttled.

**Verification:**
- `google.oauth2.id_token.verify_oauth2_token(credential, Request(), GOOGLE_CLIENT_ID)` checks the signature, `exp` and `aud`. We also re-check `iss` ∈ {accounts.google.com, https://accounts.google.com} and `aud`, and require `email_verified is True`.
- The user is found by verified email, case-insensitively, which links an existing account. Otherwise a new user is created with an unusable password. Linking an existing **non-staff** account disables its old password; staff keep it for `/admin/`. Clock skew allowed: 10 s.

**Tokens:**
- Access: 15 min, kept **in memory** by the frontend and sent as `Authorization: Bearer`.
- Refresh: 7 days, **only** as an httpOnly cookie: `df_refresh`, `Path=/api/auth/`, `SameSite=Lax`, `Secure` unless DEBUG. JavaScript can't read it.
- Each refresh rotates the token and blacklists the old one (`rest_framework_simplejwt.token_blacklist`). Reusing an old refresh token returns 401.

**Throttles:** `AUTH_GOOGLE_RATE` (default 10/min) on google; `AUTH_REFRESH_RATE` (30/min) on refresh and logout.

**CORS/CSRF:** `CORS_ALLOW_CREDENTIALS=True` only for `PUBLIC_ORIGIN` (+ `CORS_ALLOWED_ORIGINS`), plus `localhost:5173`/`4173` in DEBUG. Production is same-origin.

**Origin check (CSRF):** `/api/auth/refresh/` and `/api/auth/logout/` return 403 `bad_origin` unless `Origin` (or else the scheme+host of `Referer`) is in `CORS_ALLOWED_ORIGINS`. Requests with neither header are refused. The frontend must send `withCredentials: true` to `/api/auth/*`.

**Env:** `GOOGLE_CLIENT_ID` (public; empty = sign-in returns 401, no boot failure) and `PUBLIC_ORIGIN`.

**Migration:** `manage.py migrate` adds the `token_blacklist` tables. Old 60-minute access tokens issued before deploy keep working until they expire.
