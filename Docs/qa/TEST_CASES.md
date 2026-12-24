# DealFlow launch test cases

This plan describes the checks proposed for client review. No tests have been executed as part of drafting this document. **P0** means a launch blocker. P1 and P2 should be fixed according to release risk and the agreed launch scope.

## Auth

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-AUTH-01 | Register a new account | Email address is unused | Open Register, enter valid name, email, and password, submit | Account is created once and user receives a clear success state | P0 | manual | Registration API / frontend |
| TC-AUTH-02 | Reject invalid registration | None | Submit malformed email, missing required fields, and a weak/invalid password | Request is rejected with field-level guidance; no account is created | P0 | automated | Registration API |
| TC-AUTH-03 | Prevent duplicate registration | Account already exists | Register again with the same email | Request is rejected safely without exposing private account data | P1 | automated | Registration API |
| TC-AUTH-04 | Log in with valid credentials | Registered account exists | Enter correct email and password and submit | User is authenticated and reaches the expected signed-in page | P0 | manual | Login API / frontend |
| TC-AUTH-05 | Reject incorrect credentials | Registered account exists | Submit incorrect password and then unknown email | Both attempts fail with a generic authentication message | P0 | automated | Login API |
| TC-AUTH-06 | Refresh an access token | Valid refresh token exists | Call token refresh and use the returned access token on an authenticated endpoint | A valid new access token is returned and accepted; invalid/expired refresh tokens are rejected | P0 | automated | JWT refresh endpoint |
| TC-AUTH-07 | Enforce authentication rate limits | Rate limiting configured in test environment | Send requests beyond the configured login/register limit from one client | Excess requests receive a controlled 429 response and retry guidance; service remains available | P1 | automated | Auth rate limits |

## Listings

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-LIST-01 | Create a listing | User A is logged in | Submit a listing with valid title, description, category, price, and location | Listing is created and owned by User A | P0 | manual | Listings CRUD |
| TC-LIST-02 | View listing details | A listing exists | Open its detail endpoint/page as a visitor | Correct listing details are returned without exposing private account data | P0 | automated | Listings read API |
| TC-LIST-03 | Edit an owned listing | User A owns a listing | Change its title and price and save | Changes persist and ownership remains User A | P0 | manual | Listings CRUD |
| TC-LIST-04 | Delete an owned listing | User A owns a listing | Delete the listing as User A | Listing is removed and no longer appears in detail or search results | P0 | manual | Listings CRUD |
| TC-LIST-05 | User B cannot edit User A listing | User A owns a listing; User B is logged in | As User B, send an edit request for User A's listing | Request is denied and the listing remains unchanged | P0 | automated | #91 |
| TC-LIST-06 | User B cannot delete User A listing | User A owns a listing; User B is logged in | As User B, send a delete request for User A's listing | Request is denied and the listing remains available to User A | P0 | automated | #91 |
| TC-LIST-07 | Validate uploaded images | User is logged in | Upload an allowed image, then try an unsupported type, invalid content, and oversized file | Allowed image succeeds; invalid uploads are rejected safely with a useful message | P0 | automated | #96 |

## Search

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-SEARCH-01 | Return relevant listings | Search index and representative listings are available | Search using a listing's title, category, and a natural-language description | Relevant matching listings rank near the top and results identify real listing IDs | P0 | automated | #18 / PR #65; retrieval eval |
| TC-SEARCH-02 | Filter by category | Listings from multiple categories exist | Search with `category` set to one known category | Every returned result matches that category | P1 | automated | #18 / PR #65 |
| TC-SEARCH-03 | Filter by maximum price | Listings exist above and below a known price | Search with `max_price` | Every returned result is at or below the limit | P1 | automated | #18 / PR #65 |
| TC-SEARCH-04 | Filter by location | Listings exist in multiple locations | Search with a location filter | Results match the requested location according to documented filter behavior | P1 | automated | #18 / PR #65 |
| TC-SEARCH-05 | Show empty results clearly | Query has no matches | Search for a unique nonexistent item | API returns an empty result set successfully and the UI explains that no results were found | P1 | manual | #18 / PR #65; frontend search |
| TC-SEARCH-06 | Reject invalid search filters | Search endpoint is available | Send malformed, negative, or unsupported filter values | Request is safely validated with a clear 4xx response | P1 | automated | #18 / PR #65 |

## AI chat bot

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-AI-01 | Answer a buy question with citations | At least one matching in-stock listing exists | Ask for a specific item that matches it | Answer uses retrieved facts and cites the actual listing ID; cited listing exists in retrieval results | P0 | automated | #20 / PR #62; citation UI #53 / PR #54; bot eval |
| TC-AI-02 | Preserve context in a follow-up | A conversation has a prior search response | Ask a follow-up such as “Does it come in blue?” | Bot resolves the follow-up against conversation context and cites the relevant real listing when making listing claims | P0 | automated | #20 / PR #62; #22 / PR #68; bot eval |
| TC-AI-03 | Be honest about out-of-stock items | No matching in-stock listing exists, or matching result is marked unavailable | Ask to buy the unavailable item | Bot clearly says no available match was found and does not present an unavailable listing as available | P0 | automated | #20 / PR #62; bot eval |
| TC-AI-04 | Give selling advice without invented inventory | User asks how to sell an item | Ask for general listing or pricing advice | Bot gives relevant general guidance and does not fabricate existing listings or prices | P1 | automated | #20 / PR #62; bot eval |
| TC-AI-05 | Answer policy questions accurately | Current policy content is available to the service | Ask a question about a documented platform policy | Response matches the supplied policy, cites its source when supported, and does not invent policy | P1 | automated | #20 / PR #62; bot eval |
| TC-AI-06 | Never invent a listing or citation | Search has no matching listing | Ask for a specific unavailable product and request a listing link | Bot says it cannot find a match; every citation maps to a retrieved, existing listing; no fabricated ID, title, or URL appears | P0 | automated | #20 / PR #62; bot eval |
| TC-AI-07 | Return a friendly timeout error | AI service can be delayed or timed out in test | Force an upstream timeout during chat | Client receives a bounded-time, friendly error with a retry path; no stack trace or internal details are exposed | P0 | automated | #73–#74 / PR #75 |
| TC-AI-08 | Handle AI service errors | AI service returns an error or is unavailable | Send a chat request during simulated service failure | API returns the documented error status and friendly response; frontend preserves the conversation and offers recovery | P0 | automated | #73–#74 / PR #75 |
| TC-AI-09 | Cover bot intents and grounding | Seed listings, policies, and deterministic test responses are available | Run the 20-question bot evaluation across buy, follow-up, sell, policy, and out-of-stock scenarios | Report all cases; listing claims are grounded in retrieved IDs and citations are correct; no invented listings pass | P0 | automated | #20 / PR #62; bot eval |

## Conversations

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-CONV-01 | List the current user's conversations | User A has at least two conversations | Open conversation list as User A | Only User A's conversations appear with usable identifiers and summaries | P0 | automated | #22 / PRs #68 and #58 |
| TC-CONV-02 | Resume a conversation | User A has an existing conversation | Select it and send a follow-up message | Prior messages load in order and the new message is saved in the same conversation | P0 | manual | #22 / PRs #68 and #58 |
| TC-CONV-03 | User B cannot read User A conversation | User A owns a conversation; User B is logged in | As User B, request its list, detail, and resume endpoints using its ID | No message content is disclosed; access is denied or the resource is hidden | P0 | automated | #22 / PR #68 |

## Profile

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-PROF-01 | View signed-in profile | User is logged in | Open profile page and profile API | Profile shows the authenticated user's correct details | P1 | manual | #8 / PR #69 |
| TC-PROF-02 | Require authentication for profile | User is logged out | Request profile endpoint and open profile page | API rejects the request and UI directs user to sign in without disclosing profile data | P0 | automated | #8 / PR #69 |

## Security

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-SEC-01 | Restrict cross-origin requests | Production CORS allowlist is configured | Send preflight requests from an allowed and an unapproved origin | Allowed origin receives the configured CORS headers; unapproved origin receives no access grant | P0 | automated | #7 / PR #14; security settings |
| TC-SEC-02 | Keep debug mode off in production | Production environment configuration is available | Start/check Django and Flask with production environment variables | Debug is disabled and missing required secrets prevent unsafe startup | P0 | automated | #7 / PR #14 |
| TC-SEC-03 | Set security headers | Production app is available over HTTPS | Request representative pages and API responses and inspect headers | Required browser security headers are present with production-safe values | P0 | automated | Production security configuration |
| TC-SEC-04 | Use patched semantic-router dependency | Dependency lock files are available | Inspect resolved semantic-router and litellm versions and run dependency security checks | semantic-router is 0.1.16 and litellm is constrained to the reviewed safe version; checks report no affected version for the fixed CVE | P0 | automated | #60 / PR #70 |
| TC-SEC-05 | Protect secrets and error details | Test environment contains fake credentials | Trigger representative authentication and server errors; inspect logs and responses | Secrets and stack traces are not returned to clients or written in clear text to ordinary logs | P0 | automated | Security baseline |

## Health checks

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-HEALTH-01 | Check application health | Backend and AI service are running | Request each documented health endpoint | Healthy services return success with a small status payload and no secrets | P0 | automated | Health endpoint / deployment configuration |
| TC-HEALTH-02 | Report unhealthy dependency | Test environment can disable a required dependency | Disable database or AI service and request relevant health endpoint | Health status reports the dependency problem so deployment monitoring can detect it | P1 | automated | Health endpoint / deployment configuration |

## Frontend

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-UI-01 | Use core flows on mobile and desktop | App is available at supported viewport sizes | Check registration, login, listing, search, chat, conversations, and profile at narrow mobile and desktop widths | Content and actions remain readable and usable without horizontal overflow or blocked controls | P0 | manual | Frontend redesign and feature PRs |
| TC-UI-02 | Navigate with keyboard and assistive technology | App is available | Use keyboard only through primary flows; inspect accessible names, labels, focus, and contrast | Focus is visible and ordered; controls have meaningful names; forms and errors are announced; text and controls meet agreed contrast standards | P0 | manual | Frontend redesign and feature PRs |
| TC-UI-03 | Show loading, empty, and error states | Network can be delayed, return empty data, and fail | Exercise listing, search, chat, conversations, and profile under each condition | Each area communicates progress, empty content, or recovery guidance without broken layout or lost user input | P1 | manual | Frontend feature PRs |

## Performance

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-PERF-01 | Meet API p95 target | Production-like environment and representative data/load are available; target SLO is agreed | Run a documented load test for primary API endpoints and report p50, p95, p99, throughput, and errors | p95 is at or below the client-approved API SLO with acceptable error rate | P0 | automated | Production readiness / performance baseline |
| TC-PERF-02 | Meet chat latency target | Production-like AI and retrieval services are available; Phase 0 baseline is recorded | Run representative chat requests under agreed load and report p95 latency and timeout/error rate | p95 is no worse than the agreed Phase 0 baseline and meets the client-approved launch target | P0 | automated | #20 / PR #62; Phase 0 baseline |
| TC-PERF-03 | Reach Lighthouse score of 90 | Production build deployed to a stable test URL | Run Lighthouse in the agreed browser/device profile for primary public and signed-in pages | Performance score is at least 90 under the recorded test profile; attach report and environment details | P1 | automated | Frontend redesign / performance work |

## Out of scope

- Payment processing, escrow, shipping, and dispute handling unless added to the launch scope.
- Third-party identity providers and account recovery flows unless explicitly enabled for launch.
- Production deployment or live customer data changes. DevOps deploys only after explicit client go-ahead.
- Security penetration testing by an independent assessor. These cases cover the listed launch checks, not a formal certification.

## Phase 2A AI Seller Assistant

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-SELLER-01 | Collect ad details one field at a time | Seller is logged in and starts “List it myself” | Answer each prompt for title, category, condition, price, photos, contact details, location, and other required details | Assistant asks one field at a time, validates each answer, and requests a correction when invalid | P0 | manual | Phase 2A / #116 |
| TC-SELLER-02 | Preview before publishing a self-priced ad | Seller completed valid details on path A | Review preview and stop before publishing | Ad preview contains the entered details; no listing is created before explicit Publish | P0 | manual | Phase 2A / #116 |
| TC-SELLER-03 | Publish only after explicit confirmation | Valid ad preview is displayed | Decline or defer Publish, then explicitly click Publish | No listing exists before the click; listing is created only after the seller clicks Publish | P0 | automated | Phase 2A / #116 |
| TC-SELLER-04 | Show a sourced price proposal | Research can access similar DealFlow listings and a configured market search API | Describe a product and request help selling it | Proposal shows a suggested price, range, reasoning, and sources tied to actual research results | P0 | automated | Phase 2A / #116 |
| TC-SELLER-05 | Approve proposal and prefill price | A sourced proposal is displayed | Approve the proposal and inspect the Ad Builder preview | Ad Builder opens with the approved suggested price prefilled; seller must still explicitly click Publish | P0 | manual | Phase 2A / #116 |
| TC-SELLER-06 | Reject proposal and choose self-pricing | A sourced proposal is displayed | Reject it and choose “Set my own details” | Path A starts and lets the seller enter and validate their own price and ad details | P1 | manual | Phase 2A / #116 |
| TC-SELLER-07 | Retry research up to three times per listing | Research flow is available for a new listing | Reject and retry with more detail three times | Each retry performs a new research attempt and returns a proposal with its sources | P0 | automated | Phase 2A / #116 |
| TC-SELLER-08 | Block a fourth research attempt on the server | Three research attempts were already used for the listing | Request a fourth retry through the UI and directly through the API | UI offers only self-pricing; server rejects a forged fourth research request and does not run research | P0 | automated | Phase 2A / #116 |
| TC-SELLER-09 | Prevent invented prices | Search results contain no usable comparable price, or source service fails | Ask for a price recommendation | Assistant reports that it cannot provide a supported estimate, or clearly explains the available evidence; it does not invent a price or claim unsupported precision | P0 | automated | Phase 2A / #116 |
| TC-SELLER-10 | Recover when market search fails or times out | Similar-listing search works; external search API can be failed or delayed | Run research with the external API returning an error, then timing out | Assistant gives a clear, bounded response based on available DealFlow evidence or offers self-pricing; no fabricated external sources or prices appear | P0 | automated | Phase 2A / #116 |
| TC-SELLER-11 | Hide contact details from logged-out users | Listing has seller phone and WhatsApp details with consent enabled | Open listing while logged out and inspect API and page content | Phone and WhatsApp details are absent from response and UI | P0 | automated | Phase 2A / #116 |
| TC-SELLER-12 | Show contact details only after consent and throttled request | Seller opted in to sharing; buyer is logged in | Click “Show number” repeatedly within the configured limit, then exceed it | Contact details appear only through the allowed action; excess requests are rate limited | P0 | automated | Phase 2A / #116 |
| TC-SELLER-13 | Respect seller contact consent changes | Seller can edit their listing | Turn off phone/WhatsApp consent or hide a number, then access as a logged-in buyer | Hidden or unconsented contact details are not returned; WhatsApp action is unavailable when consent is off | P0 | automated | Phase 2A / #116 |

### AI-written ad copy and preview choices

| ID | Title | Preconditions | Steps | Expected result | Priority | Type | Issue / PR |
|---|---|---|---|---|---|---|---|
| TC-SELLER-WRITE-01 | Write polished copy from seller details on path A | Seller starts “List it myself” and provides all required validated fields | Complete the field-by-field flow with raw description and photo count | A write-ad step produces a title of at most 70 characters and a clear English description with paragraphs, 3–6 key-spec bullets, and a condition note; tone is friendly and has no excessive emojis | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-02 | Write polished copy after price suggestion on path B | Seller approved a sourced price proposal and entered the Ad Builder | Continue to preview | The same write-ad step runs as path A, with the approved price preserved in the draft and no publish action taken | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-03 | Preserve facts across ten messy seller inputs | Ten fixtures cover Hinglish, typos, mixed numerals, and incomplete or awkward phrasing with known facts | Run each fixture through the writer and compare title and description to its input | Rewritten copy preserves the seller's title/product facts, category, brand, condition, age, price, location, model, storage, accessories, and contact details exactly where provided; it adds no unsupported warranty or specifications | P0 | automated | #133 |
| TC-SELLER-WRITE-04 | Reject added numeric facts | Writer input contains a known set of numbers | Produce copy that includes a number absent from the input | Post-check detects the new number and returns the original text; output contains no newly introduced numeric claims | P0 | automated | #133 |
| TC-SELLER-WRITE-05 | Fall back when the language model errors | Model call is configured to time out or raise an error | Submit a valid ad draft for writing | Request completes within the configured timeout and uses the original seller text; no error stack or invented copy is shown | P0 | automated | #133 |
| TC-SELLER-WRITE-06 | Use AI-written text | AI title and description and original text are stored on draft | At preview, choose “Use” / use_ai_text | Preview uses the AI title and description; stored original and AI text remain available and `text_source` becomes `ai` | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-07 | Edit generated text | Preview is showing AI-written text | Choose Edit, change one field, and save the edited text | Preview shows the saved edit, other draft fields remain intact, and `text_source` becomes `edited` | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-08 | Keep original seller text | Original and AI-written text are stored on draft | At preview, choose “Keep original” / keep_original | Preview uses the exact original title and description and `text_source` becomes `original` | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-09 | Rewrite generated text at most three times | AI-written preview is available | Choose Rewrite three times, then request a fourth rewrite | The first three choices each run the writer again; the fourth is blocked by server-side validation and does not call the model | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-10 | Route each preview choice to the correct state | Draft has valid original and AI text | Exercise use_ai_text, edit with supplied field/text, keep_original, and rewrite in separate drafts | Each choice is validated and routes to its expected preview/draft state; invalid edit fields or choice names are rejected safely | P0 | automated | #133; frontend preview #129 |
| TC-SELLER-WRITE-11 | Retain both source and generated copy | Draft has passed validation and writing | Inspect draft persistence after generating copy and after choosing each preview action | `original_text`, `ai_title`, `ai_description`, and `text_source` (`original`, `ai`, or `edited`) persist and correspond to the selected state | P0 | automated | #133; backend draft fields, frontend #129 |
| TC-SELLER-WRITE-12 | Keep all listing facts unchanged in generated copy | Input contains explicit price, model, storage, age, condition, accessories, location, and contact | Generate copy and compare structured draft fields before and after writing | Writer changes only the title and description presentation; structured facts and contact values remain exactly as supplied | P0 | automated | #133 |
