# Listing seller fields and contact privacy (#110, ADR 0003)

## New Listing fields
| Field | Type | Notes |
|---|---|---|
| `condition` | `new\|like_new\|good\|fair\|poor` or `""` | |
| `brand` | string ≤100 | |
| `age_months` | int ≥0 or null | |
| `phone`, `whatsapp` | **write-only** | Indian mobile in any common format (`98765 43210`, `+91-98765-43210`, `09876543210`). Stored as E.164 `+919876543210`. Never returned by the listing API. |
| `contact_consent` | bool | Must be true for numbers to be revealed. Multipart `"true"`/`"false"` works. |
| `price_source` | `self\|ai_suggested` | default `self` |
| `status` | `draft\|published` | read-only here; changed by the draft publish endpoint (#108). Public list and detail show only `published`. |
| `has_phone`, `has_whatsapp`, `has_contact` | read-only bools | true only with consent and a number. `has_whatsapp` falls back to the phone. |

`price` must be > 0 (INR).

## GET /api/listings/<id>/contact/
- Requires login (401 anonymous). Throttled per user at `CONTACT_REVEAL_RATE` (default `10/hour`); over the limit returns 429 with `Retry-After`.
- 404 when the seller hasn't consented, has no number, or the listing isn't published. It's 404, not 403, so a hidden number's existence isn't leaked.
- `Cache-Control: private, no-store`.
```json
{"phone": "+919876543210", "whatsapp": "+919123456789", "whatsapp_url": "https://wa.me/919123456789"}
```
`whatsapp` falls back to `phone` when blank. `phone` can be null when only WhatsApp was given.
