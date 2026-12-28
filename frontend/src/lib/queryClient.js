import { QueryClient } from "@tanstack/react-query";

/** Query keys in one place, so mutations invalidate the right caches. */
export const qk = {
  listings: () => ["listings"],
  search: (params) => ["listings", "search", params],
  listing: (id) => ["listings", "detail", String(id)],
  me: () => ["me"],
  myListings: (username) => ["me", "listings", username || null],
  drafts: () => ["me", "drafts"],
};

const NO_RETRY = new Set([400, 401, 403, 404, 422, 429]);
/** Network blips and 5xx get one more try; client errors never. The axios interceptor already did the
 *  single silent token refresh + replay for a 401, so a 401 reaching here means the session is gone. */
export function shouldRetry(failureCount, err) {
  if (err?.name === "CanceledError") return false;
  const s = err?.response?.status;
  if (s && (NO_RETRY.has(s) || s < 500)) return false;
  return failureCount < 1;
}

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, gcTime: 5 * 60_000, retry: shouldRetry, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}
export const queryClient = makeQueryClient();
