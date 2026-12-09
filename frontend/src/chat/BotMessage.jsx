import { parseCitations } from "./citations";
import ListingCard from "./ListingCard";

function BotMessage({ text, listings = [], onOpenListing }) {
  const { segments, cited } = parseCitations(text, listings);

  return (
    <div className="max-w-[75%] space-y-2">
      <div className="p-4 rounded-2xl rounded-tl-none shadow-sm text-sm bg-white text-gray-800 border border-gray-100">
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
