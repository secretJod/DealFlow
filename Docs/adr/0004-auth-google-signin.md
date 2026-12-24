# ADR 0004: Auth with Google Sign-In and a rotating refresh cookie

- **Status:** Proposed (2026-12-24)
- **Decision by:** client (Google Sign-In replaces username/password for all users)
- **Supersedes:** password login `/api/token/` and `/api/register/`
- **Related:** guide on branch `feat/google-auth-guide` (7f8b466), deploy #139, ADR 0002

## Context

Today users register and log in with a password. SimpleJWT returns an access token (60 min) and a refresh token (1 day), and the frontend stores the access token in `localStorage` (`chat.js`, `listings.js`, `seller.js`). Any XSS can read that token, and the app also has to store passwords.

The client decided that Google Sign-In replaces both login and registration. Django admin keeps its password login, for staff only.

## Decision

1. **Front door.** The Google Identity Services (GIS) button (`@react-oauth/google`, `VITE_GOOGLE_CLIENT_ID`) gives the browser a Google **ID token**. We never use Google access tokens or the OAuth code flow, and we never call Google APIs for the user.
2. **Verification happens in Django.** `POST /api/auth/google/ {credential}` calls `google.oauth2.id_token.verify_oauth2_token(credential, Request(), GOOGLE_CLIENT_ID)`, which checks:
   - the signature, against Google's JWKS (google-auth caches the keys);
   - the `aud`, which must equal `GOOGLE_CLIENT_ID`;
   - the `iss`, which must be `accounts.google.com` or `https://accounts.google.com`;
   - the `exp`, with a small clock skew allowed (`clock_skew_in_seconds=10`).

   On top of that, the view rejects the token unless `email_verified is True`. Any failure returns **401** `{error:{code:"invalid_google_token", ...}}`.
3. **Account linking.** Find or create the user by the **verified** email, case-insensitively, inside `transaction.atomic()` with `select_for_update`. An existing password account with the same email is linked, which is safe because Google has verified the address. Linked or created users get `set_unusable_password()` unless they are `is_staff`, so staff can still use `/admin/`. Linking is **by verified email** (client spec). A `sub` column (`SocialIdentity`) is an optional follow-up: email-only linking assumes a Google address is never reassigned to another person, which is acceptable for consumer Gmail at our scale. The username is derived from the email and made unique.
4. **Our own tokens.** Google proves who the user is once. After that, the API only trusts JWTs that we sign.
   - **Access token:** 15 min. Returned in the JSON body `{access, user}`. The frontend keeps it **in memory only**.
   - **Refresh token:** 7 days. Sent **only** as a cookie: `df_refresh`, `HttpOnly`, `Secure` (except when `DEBUG`), `SameSite=Lax`, `Path=/api/auth/`. It never appears in a response body.
   - `ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`, and `rest_framework_simplejwt.token_blacklist` is added to INSTALLED_APPS.
5. **Endpoints**

   | Endpoint | Auth | Result |
   |---|---|---|
   | `POST /api/auth/google/` | Google credential | 200 `{access, user}` and sets the cookie |
   | `POST /api/auth/refresh/` | cookie | 200 `{access}` and sets a **new** cookie; the old token is blacklisted |
   | `POST /api/auth/logout/` | cookie (bearer optional) | 204; blacklists the token and clears the cookie (`Max-Age=0`, same path) |
   | `/api/token/`, `/api/token/refresh/`, `/api/register/` | none | **removed (404)** |

   Reusing a blacklisted or rotated refresh token returns 401 and clears the cookie. Logout is idempotent and returns 204 even when there is no cookie.
6. **CSRF.** The cookie is the only credential for refresh and logout, so these two views need protection against cross-site requests:
   - **SameSite=Lax** stops a cross-site `fetch`/form POST from carrying the cookie.
   - **Origin check (defence in depth):** refresh and logout return 403 unless `Origin` (or `Referer`) is in `CORS_ALLOWED_ORIGINS`.

   The Google endpoint needs no CSRF check, because its credential is in the request body. Bearer-authenticated APIs are not affected by this.
7. **CORS.**
   - `CORS_ALLOW_CREDENTIALS=True`.
   - `CORS_ALLOWED_ORIGINS` is exactly `PUBLIC_ORIGIN`, plus `http://localhost:5173` when `DEBUG`. Never `*`.
   - `CSRF_TRUSTED_ORIGINS` uses the same list.
8. **Throttling.** Scoped DRF throttles: `auth_google` at 10/min per IP and `auth_refresh` at 30/min per IP. Both return 429 in the ADR 0002 error shape.
9. **Proxy (prod-mac).** The public URL is workers.dev → Cloudflare Worker → cloudflared → nginx gateway → Django. The SPA and the API share **one origin** (`VITE_API_URL=""`), so the cookie is first-party.
   - Django needs `SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO","https")` so `request.is_secure()` is true.
   - nginx must forward `X-Forwarded-Proto https` and the real `Host` (the tunnel already sets Host to the workers.dev name, which must be in `ALLOWED_HOSTS`).
   - DevOps owns these checks in #139.
10. **Local dev.** Use `VITE_API_URL=http://localhost:8000`, **not** `127.0.0.1`. `localhost:5173` → `localhost:8000` is same-site, so a Lax cookie is sent. `127.0.0.1` counts as a different site, so the session would silently fail to restore. Add `http://localhost:5173` to the Google client's *Authorized JavaScript origins*.

## Sequence

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (React)
  participant G as Google GIS
  participant D as Django /api/auth
  B->>G: Continue with Google
  G-->>B: ID token (JWT, aud=client id)
  B->>D: POST /google/ {credential}
  D->>D: verify sig, aud, iss, exp, email_verified
  D->>D: find by verified email (link), else create
  D-->>B: 200 {access, user} + Set-Cookie refresh (HttpOnly, Path=/api/auth/)
  Note over B: access token kept in memory only
  B->>D: GET /api/... Authorization: Bearer access
  D-->>B: 401 (access expired after 15 min)
  B->>D: POST /refresh/ (cookie, Origin checked)
  D->>D: blacklist old refresh, issue new pair
  D-->>B: 200 {access} + Set-Cookie new refresh
  B->>D: retry original request once
  Note over B,D: on page load: POST /refresh/ silently to restore the session
  B->>D: POST /logout/
  D-->>B: 204, refresh blacklisted, cookie cleared
```

## Frontend contract

- One shared axios client with `withCredentials: true`; the access token lives in a module variable.
- The 401 interceptor makes **one** in-flight refresh (a shared promise, so parallel 401s don't trigger parallel refreshes, which rotation would turn into reuse → 401) and then retries the request once. If refresh fails, it clears the token and shows "Continue with Google".
- On app load the client calls refresh silently. The resulting 401 is expected for logged-out users and must not be logged as an error.
- No `localStorage` / `sessionStorage` token anywhere.

## Consequences

- **Security:** there are no passwords to leak or reset, and XSS can no longer steal a long-lived token (the refresh token is HttpOnly). A stolen access token is good for at most 15 min.
- **Cost:** the blacklist tables grow by one row per refresh. Run `manage.py flushexpiredtokens` daily (DevOps cron), or the tables grow without bound. Google Sign-In itself costs nothing.
- **Dependencies:** adds `google-auth` (pure Python, about 1 MB, no RAM concern) and `@react-oauth/google`.
- **Lock-in and availability:** users without a Google account cannot sign in. That is a product decision, accepted by the client. If Google's JWKS cannot be fetched, sign-in fails, but existing sessions keep refreshing without Google.
- **Migration:** existing users are linked automatically on their first Google login with the same email. Accounts whose email does not match any Google account become unreachable. That is acceptable at the current user count; staff use admin.

## Rejected alternatives

- **Refresh token in localStorage, or access token in a cookie:** XSS exposure, or every API would need CSRF protection.
- **dj-rest-auth / django-allauth:** heavy for one provider, and the guide already uses google-auth directly.
- **Using Google tokens as our API tokens:** we wouldn't control lifetime or revocation, and every request would need verification.
