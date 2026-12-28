import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { qk } from "../lib/queryClient";
import { createListing, deleteListing, getListing, getMyListings, searchListings, updateListing } from "./listings";

/** Home search + filters: the previous results stay on screen while new filters load. */
export const useSearchListings = (filters) =>
  useQuery({ queryKey: qk.search(filters), queryFn: ({ signal }) => searchListings(filters, { signal }), placeholderData: keepPreviousData });

export const useListing = (id, options = {}) =>
  useQuery({ queryKey: qk.listing(id), queryFn: ({ signal }) => getListing(id, { signal }), enabled: id != null, ...options });

export const useMyListings = (username) =>
  useQuery({ queryKey: qk.myListings(username), queryFn: ({ signal }) => getMyListings(username, { signal }), enabled: Boolean(username) });

/** After any listing write: lists, search results and "my" listings are stale; the detail gets the fresh row. */
export function invalidateListings(qc, listing) {
  if (listing?.id != null) qc.setQueryData(qk.listing(listing.id), listing);
  qc.invalidateQueries({ queryKey: qk.listings() });
  qc.invalidateQueries({ queryKey: qk.me() });
}

export function useSaveListing(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fields) => (id ? updateListing(id, fields) : createListing(fields)),
    onSuccess: (saved) => invalidateListings(qc, saved),
  });
}

export function useDeleteListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id) => deleteListing(id),
    onSuccess: (_d, id) => {
      qc.removeQueries({ queryKey: qk.listing(id) });
      invalidateListings(qc);
    },
  });
}
