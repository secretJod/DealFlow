import { describe, expect, it, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { makeQueryClient } from "../lib/queryClient";

vi.mock("./listings", () => ({
  searchListings: vi.fn(),
  getListing: vi.fn(),
  getMyListings: vi.fn(),
  createListing: vi.fn(),
  updateListing: vi.fn(),
  deleteListing: vi.fn(),
}));
import * as L from "./listings";
import { useDeleteListing, useListing, useSearchListings } from "./queries";

let qc;
const wrapper = ({ children }) => <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
beforeEach(() => { qc = makeQueryClient(); vi.clearAllMocks(); });

describe("useSearchListings", () => {
  it("keeps the previous results on screen while new filters load", async () => {
    let release;
    L.searchListings.mockResolvedValueOnce(["a"]).mockImplementationOnce(() => new Promise((r) => { release = () => r(["b"]); }));
    const { result, rerender } = renderHook(({ f }) => useSearchListings(f), { wrapper, initialProps: { f: { q: "" } } });
    await waitFor(() => expect(result.current.data).toEqual(["a"]));
    rerender({ f: { q: "bike" } });
    expect(result.current.data).toEqual(["a"]);
    expect(result.current.isPlaceholderData).toBe(true);
    await act(async () => release());
    await waitFor(() => expect(result.current.data).toEqual(["b"]));
  });
});

describe("useListing", () => {
  it("does not retry a 404", async () => {
    L.getListing.mockRejectedValue(Object.assign(new Error("nf"), { response: { status: 404 } }));
    const { result } = renderHook(() => useListing(5), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(L.getListing).toHaveBeenCalledTimes(1);
  });
});

describe("useDeleteListing", () => {
  it("drops the detail cache and invalidates the lists", async () => {
    L.deleteListing.mockResolvedValue();
    qc.setQueryData(["listings", "detail", "5"], { id: 5 });
    qc.setQueryData(["listings", "search", {}], [{ id: 5 }]);
    const { result } = renderHook(() => useDeleteListing(), { wrapper });
    await act(() => result.current.mutateAsync(5));
    expect(qc.getQueryData(["listings", "detail", "5"])).toBeUndefined();
    expect(qc.getQueryState(["listings", "search", {}]).isInvalidated).toBe(true);
  });
});
