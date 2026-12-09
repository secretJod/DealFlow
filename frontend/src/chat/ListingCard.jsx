import { mediaUrl } from "../api/client";

function ListingCard({ listing, onOpen }) {
  const img = listing.image_url || listing.image;
  return (
    <button
      type="button"
      onClick={() => onOpen(listing.id)}
      className="flex items-center gap-3 w-full text-left bg-white border border-gray-200 rounded-xl p-2 hover:border-teal-700 hover:shadow transition"
    >
      {img ? (
        <img src={mediaUrl(img)} alt={listing.title} className="w-14 h-14 object-cover rounded-lg flex-shrink-0" />
      ) : (
        <div className="w-14 h-14 rounded-lg bg-gray-100 flex items-center justify-center text-xs text-gray-400 flex-shrink-0">
          No image
        </div>
      )}
      <div className="min-w-0">
        <p className="font-semibold text-gray-800 truncate">{listing.title}</p>
        <p className="text-teal-900 font-bold">₹ {listing.price}</p>
        {listing.location && <p className="text-xs text-gray-500 truncate">📍 {listing.location}</p>}
      </div>
    </button>
  );
}

export default ListingCard;
