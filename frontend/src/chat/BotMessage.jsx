import { parseCitations } from "./citations";
import ListingCard from "./ListingCard";

// Legacy v1 replies embed a raw image URL; removed once /chat v1 is gone (#20).
const IMAGE_URL = /(https?:\/\/[^\s]+?\.(?:png|jpe?g|gif|webp))/i;

function BotMessage({ text, listings = [], onOpenListing }) {
  const legacyImage = listings.length === 0 ? text.match(IMAGE_URL)?.[0] : null;
  const body = legacyImage ? text.replace(legacyImage, "").trim() : text;
  const { segments, cited } = parseCitations(body, listings);

  return (
    <div className="max-w-[75%] space-y-2">
      <div className="p-4 rounded-2xl rounded-tl-none shadow-sm text-sm bg-white text-gray-800 border border-gray-100">
        {legacyImage && (
          <img
            src={legacyImage}
            alt="DealFlow Product"
            className="w-full h-auto max-h-60 object-cover rounded-lg mb-2 shadow-sm border border-gray-100"
            onError={(e) => (e.currentTarget.style.display = "none")}
          />
        )}
        <p className="whitespace-pre-wrap">
          {segments.map((s, i) =>
            s.type === "text" ? (
              <span key={i}>{s.text}</span>
            ) : (
              <button
                key={i}
                type="button"
                onClick={() => onOpenListing(s.listing.id)}
                title={s.listing.title}
                className="inline-flex items-center mx-0.5 px-2 py-0.5 rounded-full bg-teal-50 text-teal-900 text-xs font-semibold border border-teal-200 hover:bg-teal-100 align-baseline"
              >
                {s.listing.title.length > 24 ? `${s.listing.title.slice(0, 24)}…` : s.listing.title}
              </button>
            ),
          )}
        </p>
      </div>
      {cited.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2">
          {cited.map((l) => (
            <ListingCard key={l.id} listing={l} onOpen={onOpenListing} />
          ))}
        </div>
      )}
    </div>
  );
}

export default BotMessage;
