# Google Sign-In QA test cases

Issue #149 tracks this QA plan. The cases below are intended for review before execution. Until the client supplies `GOOGLE_CLIENT_ID`, use environment placeholders and mocked Google credentials. Mocked tests must verify audience, issuer, expiry, and verified email claims without depending on a real Google account.

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-GAUTH-01 | Sign in with a valid Google credential | Backend has a test `GOOGLE_CLIENT_ID`; Google verifier is mocked with valid `aud`, `iss`, `exp`, and `email_verified=true` claims | Submit `{credential}` to `POST /api/auth/google/` | User is found or created by verified email; response contains access token and user; refresh token is set only in an HttpOnly, SameSite=Lax cookie with `/api/auth/` path and Secure outside DEBUG | P0 | automated | Google auth backend; Frontend sign-in |
| TC-GAUTH-02 | Reject credential with wrong audience | Google verifier mock returns a credential with a different audience | Submit credential to Google auth endpoint | Request is rejected with 401; no account or session is created | P0 | automated | Google auth backend |
| TC-GAUTH-03 | Reject expired credential | Verifier mock reports expiry in the past | Submit credential | Request is rejected with 401; no account or session is created | P0 | automated | Google auth backend |
| TC-GAUTH-04 | Reject unverified email | Credential is otherwise valid but has `email_verified=false` | Submit credential | Request is rejected; no user is created or linked | P0 | automated | Google auth backend |
| TC-GAUTH-05 | Validate issuer | Credential has an issuer outside Google's accepted issuer values | Submit credential | Request is rejected with 401 and no session is issued | P0 | automated | Google auth backend |
| TC-GAUTH-06 | Link existing account by verified email | A user already exists with the same email as a valid verified Google identity | Sign in using that credential | Existing user is returned and linked; no duplicate user is created | P0 | automated | Google auth backend |
| TC-GAUTH-07 | Throttle Google sign-in and refresh | Endpoint rate limits are configured in test environment | Send requests above each configured limit | Excess requests receive 429 with safe response content; valid requests below the limit still work | P1 | automated | Google auth backend |
| TC-GAUTH-08 | Rotate refresh cookie | Valid refresh cookie is present and rotation/blacklist settings are enabled | POST `/api/auth/refresh/` with credentials | New access token is returned and refresh cookie rotates with the expected cookie attributes; prior refresh token is blacklisted | P0 | automated | Google auth backend |
| TC-GAUTH-09 | Reject reuse of rotated refresh token | A refresh token was already rotated and blacklisted | Submit the old token through the cookie path | Endpoint returns 401 and does not issue a new session | P0 | automated | Google auth backend |
| TC-GAUTH-10 | Logout and clear session cookie | Valid refresh cookie is present | POST `/api/auth/logout/` with credentials | Refresh token is blacklisted and cookie is cleared with matching path and security attributes | P0 | automated | Google auth backend; Frontend logout |
| TC-GAUTH-11 | Restore session after browser reload | User previously signed in; browser retains refresh cookie; access token is memory-only | Reload the app | App silently calls refresh with credentials, restores the signed-in state, and does not require another Google prompt | P0 | manual | Google auth frontend |
| TC-GAUTH-12 | Refresh silently after access token expiry | Access token is expired; valid refresh cookie exists | Make an API request through shared Axios client | One refresh request is made; successful refresh retries the original request once with the new in-memory access token | P0 | automated | Google auth frontend |
| TC-GAUTH-13 | Handle failed refresh in interceptor | Access token is expired and refresh cookie is missing, expired, or blacklisted | Make a protected API request | At most one refresh attempt occurs; user is signed out and directed to Google sign-in; no retry loop occurs | P0 | automated | Google auth frontend |
| TC-GAUTH-14 | Keep access token out of localStorage | Google sign-in succeeds | Inspect localStorage and exercise chat, listing, and seller API clients | No access token is written to or read from localStorage; all API calls use the shared client and in-memory token | P0 | automated | Google auth frontend; remove legacy token storage |
| TC-GAUTH-15 | Remove password login and registration endpoints | Backend is running with Google auth routes | POST to legacy `/api/token/` and `/api/register/` | Both endpoints return 404 and do not issue tokens or create users; Django admin staff login remains available | P0 | automated | Google auth backend |
| TC-GAUTH-16 | Show Google Sign-In entry points | Frontend has a placeholder `VITE_GOOGLE_CLIENT_ID` | Open navbar and a protected route while logged out | “Continue with Google” is available at both entry points and starts GIS sign-in; password login/register links and pages are absent | P1 | manual | Google auth frontend |
| TC-GAUTH-17 | Preserve cookie and CSRF origin restrictions | Test origins include configured `PUBLIC_ORIGIN`, localhost:5173, and an unapproved origin | Send credentialed preflight and auth requests from each origin | Only approved origins receive credentialed CORS permission; cookies use SameSite=Lax and production Secure setting; unapproved origins cannot use the session | P0 | automated | Google auth backend; DevOps config |

## Test setup notes

- Backend tests should mock `google.oauth2.id_token.verify_oauth2_token` and supply controlled claims for valid, wrong audience, expired, unverified email, and linking cases.
- Frontend tests should mock GIS and the refresh endpoint. They should assert the access token remains in memory and that the interceptor makes one refresh attempt before retrying once.
- Production deployment verification should confirm `GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID` are configured without recording their values in test output or documentation.

## Headed browser acceptance sequence

Run this against the conflict-free release preview after backend PR #155 and frontend PR #157 are integrated. Use the configured client ID without copying it into logs or artifacts.

1. Start logged out, click “Continue with Google”, and complete the Google chooser. Confirm the signed-in UI and authenticated API access.
2. Reload the page. Confirm the refresh cookie restores the session without showing the Google chooser again.
3. In a controlled test, expire the access token and make a protected request. Confirm one silent refresh and one successful retry.
4. Click Log out. Confirm the refresh cookie is cleared, protected content is unavailable, and the UI returns to logged out.
5. Inspect browser storage. Confirm the access token is absent from localStorage and sessionStorage.
6. Confirm `/api/token/` and `/api/register/` return 404 while Django admin staff password login remains available.

Capture the release commit, screenshots, video/trace, console errors, and relevant network status. Do not include Google credential contents or configured ID values.
