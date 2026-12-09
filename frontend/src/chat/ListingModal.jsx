import { useEffect, useState } from "react";
import api, { mediaUrl } from "../api/client";

// Shows full listing details. Rendered with key={id} so state resets per listing.
function ListingModal({ id, onClose }) {
  const [listing, setListing] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api
      .get(`/api/listings/${id}/`, { signal: controller.signal })
      .then((res) => setListing(res.data))
      .catch((err) => {
        if (err.name !== "CanceledError") setError("This listing is no longer available.");
      });
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      controller.abort();
      window.removeEventListener("keydown", onKey);
    };
  }, [id, onClose]);

  const img = listing && (listing.image_url || listing.image);
  const contact = listing?.seller_email
    ? `mailto:${listing.seller_email}?subject=${encodeURIComponent(`Interested in ${listing.title}`)}`
    : null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={listing?.title || "Listing details"}
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4"
    >
      <div onClick={(e) => e.stopPropagation()} className="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden">
        {!listing && !error && <p className="p-8 text-center text-gray-500">Loading…</p>}
        {error && <p className="p-8 text-center text-red-600">{error}</p>}
        {listing && (
          <>
            {img && <img src={mediaUrl(img)} alt={listing.title} className="w-full h-56 object-cover" />}
            <div className="p-5 space-y-2">
              <h3 className="text-xl font-bold">{listing.title}</h3>
              <p className="text-2xl font-bold text-teal-900">₹ {listing.price}</p>
              <p className="text-sm text-gray-500">
                {listing.category && <span>{listing.category} · </span>}📍 {listing.location}
              </p>
              {listing.description && <p className="text-gray-700 whitespace-pre-wrap">{listing.description}</p>}
              {contact && (
                <a href={contact} className="block text-center bg-teal-900 text-white font-bold py-2 rounded hover:bg-teal-700">
                  Contact seller
                </a>
              )}
            </div>
          </>
        )}
        <button onClick={onClose} className="w-full py-3 border-t text-gray-600 hover:bg-gray-50">
          Close
        </button>
      </div>
    </div>
  );
}

export default ListingModal;
