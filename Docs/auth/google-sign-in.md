# Google Sign-In + rotating refresh cookie

> **Status:** client decision 2026-12-24. The source of truth is ADR 0004 (Architect), and this page follows it. If the two disagree, the ADR wins; please open an issue.
> Exact request/response shapes and error codes: [`Docs/api/auth.md`](../api/auth.md) (from the Backend PR #155, matches the code).
> This page replaces the hands-on guide `GOOGLE_AUTH_GUIDE.md` on branch `feat/google-auth-guide`.
> Docs issue: #148.

Google Sign-In is the **only** way users log in. There is no username/password login or register anymore. Django admin keeps its password login, for staff only.

## 1. The rules
| Rule | Value |
|---|---|
| Who proves identity | Google, once per sign-in, with an **ID token** from the GIS button |
| What the app uses afterwards | **Our own** SimpleJWT tokens. Google tokens are never stored. |
| Access token | 15 min. Lives **in memory only** (a React variable). Never stored in localStorage or sessionStorage. |
| Refresh token | 7 days. An **httpOnly** cookie: `Secure` (except when `DEBUG`), `SameSite=Lax`, `Path=/api/auth/`. JavaScript can't read it. |
| Rotation | Each refresh returns a new refresh cookie, and the old one is blacklisted (`ROTATE_REFRESH_TOKENS`, `BLACKLIST_AFTER_ROTATION`). Reusing an old one returns **401**. |
| Account linking | Users are matched by **verified** email. A Google user with the same email as an existing account signs into that account. |
| Checks on the Google token | Signature (Google keys), `aud == GOOGLE_CLIENT_ID`, `iss` (accounts.google.com), `exp`, `email_verified == true` |
| CORS / CSRF | Credentials are allowed only from `PUBLIC_ORIGIN` (prod) and `http://localhost:5173` |
| Throttling | `/api/auth/google/` and `/api/auth/refresh/` are rate limited (they return 429 when exceeded) |
| Removed | `POST /api/register/` and `POST /api/token/` → **404** |

## 2. Flow
```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant R as React (memory: access)
  participant G as Google (GIS)
  participant D as Django /api/auth/*
  U->>R: clicks "Continue with Google"
  R->>G: GIS popup (VITE_GOOGLE_CLIENT_ID)
  G-->>R: ID token (credential)
  R->>D: POST /api/auth/google/ {credential}
  D->>D: verify_oauth2_token: signature, aud, iss, exp, email_verified
  D->>D: find or create the user by verified email
  D-->>R: 200 {access, user} + Set-Cookie refresh (httpOnly, Path=/api/auth/)
  R->>D: API calls with Authorization: Bearer access
  Note over R,D: 15 min later the API returns 401
  R->>D: POST /api/auth/refresh/ (cookie sent automatically)
  D->>D: blacklist the old refresh token, issue a new one
  D-->>R: 200 {access} + Set-Cookie new refresh
  R->>D: retries the original request once
  Note over R,D: Page reload: memory is empty
  R->>D: on app load, POST /api/auth/refresh/ silently
  D-->>R: 200 {access} (or 401 → show "Continue with Google")
  U->>R: Logout
  R->>D: POST /api/auth/logout/
  D-->>R: 204, refresh token blacklisted, cookie cleared
```

**Frontend rules.** One shared axios client with `withCredentials: true`. Its 401 interceptor calls `/api/auth/refresh/` **once**, then retries the request. If the refresh also fails, the user is signed out. There are no `localStorage.access_token` reads anywhere (`chat.js`, `listings.js`, `seller.js`).

## 3. Client setup: Google Cloud (one time, about 10 minutes)
Only the client does this, because it creates the app's identity with Google.
1. Open https://console.cloud.google.com, then create or select a project (for example "DealFlow").
2. **APIs & Services → OAuth consent screen (Google Auth Platform → Branding/Audience):**
   - User type **External**. Fill in the app name "DealFlow", a support email and a developer contact email.
   - Scopes: only the defaults (`openid`, `email`, `profile`). Nothing sensitive, so no Google review is needed.
   - While in **Testing**, only the listed test users can sign in. Add yourself. **Publish** the app ("In production") when real users should get in.
3. **Credentials → Create credentials → OAuth client ID → Web application.**
   - **Authorized JavaScript origins:**
     - `http://localhost:5173`
     - `http://localhost` (GIS sometimes needs both locally)
     - `https://dealflow.shares.zrok.io`
   - **Authorized redirect URIs:** none. The popup/ID-token flow doesn't use redirects.
4. Copy the **Client ID** (`…apps.googleusercontent.com`). It isn't secret, but keep it in env files, not in code. You **don't** need the client secret. Don't paste the secret anywhere.
5. Give the Client ID to the team as environment values. DevOps wires these into compose and `deploy.yml` (#139):
   | Where | Variable |
   |---|---|
   | `backend/.env`, production env | `GOOGLE_CLIENT_ID=<id>` |
   | `frontend/.env`, frontend **build arg** | `VITE_GOOGLE_CLIENT_ID=<id>` |
   Both must be the **same** value. Vite bakes the frontend one in at build time, so you need to rebuild after changing it.

## 4. Local setup
```bash
# backend/.env
GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
# frontend/.env
VITE_GOOGLE_CLIENT_ID=<same id>
```
Run `python manage.py migrate` once, because the token blacklist adds tables. Then open http://localhost:5173 and click **Continue with Google**.
Until the client supplies the ID, the backend tests mock Google (`verify_oauth2_token` is patched), so CI doesn't need a real ID.

## 5. Check that it works
| Check | Expected |
|---|---|
| Sign in | You land signed in. DevTools → Application → Cookies shows `df_refresh` (HttpOnly ✓, Path `/api/auth/`). |
| No token in storage | Local Storage and Session Storage contain **no** `access_token` or `refresh_token` |
| Reload the page | You're still signed in (a silent `POST /api/auth/refresh/` on load) |
| After 15 min | The next API call gets 401, refresh is called, the call is retried, and the user notices nothing |
| Logout | The cookie is gone. Reloading leaves you signed out. |
| Old endpoints | `POST /api/token/` and `POST /api/register/` → 404 |

## 6. Common errors
| Error | Fix |
|---|---|
| `origin_mismatch`, or the button doesn't render | Add the exact origin (scheme + host + port) under Authorized JavaScript origins. Changes can take a few minutes. |
| 401 on `/api/auth/google/` | Backend `GOOGLE_CLIENT_ID` ≠ frontend `VITE_GOOGLE_CLIENT_ID`, the system clock is wrong, or the Google email isn't verified |
| Signed out after every reload in prod | The cookie isn't `Secure`, or Django thinks the request is http. Behind cloudflared, `X-Forwarded-Proto: https` must reach Django (`SECURE_PROXY_SSL_HEADER`), and the Host must be in `ALLOWED_HOSTS`. |
| 403 `bad_origin` on refresh/logout | The request's `Origin` (or `Referer`) isn't in `CORS_ALLOWED_ORIGINS`. That list is `PUBLIC_ORIGIN`, plus localhost:5173/4173 in DEBUG. Postman needs the `Origin` header (`frontendOrigin` variable). |
| Refresh works locally but not in prod | CORS is missing `PUBLIC_ORIGIN` with `CORS_ALLOW_CREDENTIALS`, or the frontend calls a different site than the cookie's |
| "Access blocked: app not verified / not a test user" | The consent screen is in Testing. Add the user as a test user, or publish the app. |
