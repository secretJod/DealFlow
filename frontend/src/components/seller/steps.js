import { CATEGORIES, CITIES } from "../../api/listings";
import { CONDITIONS, normalizePhone, toConditionValue } from "../../api/seller";

/*
 * One question per step. Each step: { key, ask, input: "text"|"textarea"|"number"|"chips"|"photo"|"phone",
 *   chips?, validate?(value, draft) → error|null, skip?: label, when?(draft) }.
 */
export const BUILD_STEPS = [
  { key: "title", ask: "Let's build your ad. What are you selling?", input: "text", placeholder: "e.g. Trek road bike, 54cm",
    validate: (v) => (v.trim().length < 3 ? "Give it a title of at least 3 characters." : v.length > 200 ? "Keep it under 200 characters." : null) },
  { key: "category", ask: "Which category fits best?", input: "chips", chips: CATEGORIES },
  { key: "condition", ask: "What condition is it in?", input: "chips", chips: CONDITIONS.map((c) => c.label), map: toConditionValue },
  { key: "price", ask: "What price are you asking (₹)?", input: "number", placeholder: "e.g. 14500",
    validate: (v) => { const n = Number(v); return !Number.isFinite(n) || n <= 0 ? "Enter a price greater than 0." : n > 1e8 ? "That price looks too high." : null; } },
  { key: "image", ask: "Add a photo. Ads with photos sell much faster.", input: "photo", skip: "Skip photo" },
  { key: "location", ask: "Which city can buyers pick it up from?", input: "text", chips: CITIES.slice(0, 6), placeholder: "City",
    validate: (v) => (v.trim().length < 2 ? "Enter a city." : null) },
  { key: "description", ask: "Anything buyers should know? Age, accessories, defects…", input: "textarea", skip: "Skip",
    validate: (v) => (v && v.trim().length < 10 ? "Add a bit more detail (10+ characters), or skip." : null) },
  { key: "contact_consent", ask: "Show your phone number to logged-in buyers? They see it only after clicking \"Show number\", and you can hide it any time.", input: "chips",
    chips: ["Yes, show it", "No, keep it hidden"], map: (v) => v.startsWith("Yes") },
  { key: "phone", ask: "What's your mobile number?", input: "phone", placeholder: "98765 43210", when: (d) => d.contact_consent,
    validate: (v) => (normalizePhone(v) ? null : "Enter a 10-digit Indian mobile number."), map: normalizePhone },
  { key: "whatsapp", ask: "Is that number on WhatsApp?", input: "phone", chips: ["Same number", "No WhatsApp"], placeholder: "Or type another number",
    when: (d) => d.contact_consent,
    validate: (v) => (v === "Same number" || v === "No WhatsApp" || normalizePhone(v) ? null : "Enter a valid number, or pick an option."),
    map: (v, d) => (v === "Same number" ? d.phone : v === "No WhatsApp" ? "" : normalizePhone(v)) },
];


const byKey = Object.fromEntries(BUILD_STEPS.map((s) => [s.key, s]));

/** "Help me sell": describe → research/proposal (price step) → photo → contact → preview. */
export const HELP_STEPS = [
  { ...byKey.title, ask: "Tell me what you're selling. Brand and model help most." },
  byKey.category,
  byKey.condition,
  byKey.location,
  { ...byKey.description, ask: "Describe it: age, accessories, any defects. The more detail, the better the estimate.", skip: undefined,
    validate: (v) => (v.trim().length < 10 ? "Add a bit more detail (10+ characters)." : null) },
  { ...byKey.price, input: "research" },
  byKey.image,
  byKey.contact_consent,
  byKey.phone,
  byKey.whatsapp,
];
