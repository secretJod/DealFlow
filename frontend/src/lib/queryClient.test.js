import { describe, expect, it } from "vitest";
import { makeQueryClient, qk, shouldRetry } from "./queryClient";
import { invalidateListings } from "../api/queries";

const httpErr = (status) => Object.assign(new Error("x"), { response: { status } });

describe("shouldRetry", () => {
  it.each([400, 401, 403, 404, 429])("never retries %s", (s) => expect(shouldRetry(0, httpErr(s))).toBe(false));
  it("retries a 5xx or network error once", () => {
    expect(shouldRetry(0, httpErr(503))).toBe(true);
    expect(shouldRetry(1, httpErr(503))).toBe(false);
    expect(shouldRetry(0, new Error("Network Error"))).toBe(true);
  });
  it("never retries a cancelled request", () => expect(shouldRetry(0, Object.assign(new Error(), { name: "CanceledError" }))).toBe(false));
});

describe("query keys", () => {
  it("nests search and detail under listings, my listings under me", () => {
    expect(qk.search({ q: "bike" }).slice(0, 1)).toEqual(qk.listings());
    expect(qk.listing(7)).toEqual(["listings", "detail", "7"]);
    expect(qk.myListings("a")[0]).toBe("me");
  });
  it("defaults: listings stale after 30 s", () => {
    expect(makeQueryClient().getDefaultOptions().queries.staleTime).toBe(30_000);
  });
});

describe("invalidateListings", () => {
  it("marks lists, search and my listings stale and stores the saved detail", () => {
    const qc = makeQueryClient();
    qc.setQueryData(qk.search({ q: "" }), [1]);
    qc.setQueryData(qk.myListings("a"), [1]);
    qc.setQueryData(qk.drafts(), []);
    invalidateListings(qc, { id: 9, title: "New" });
    expect(qc.getQueryState(qk.search({ q: "" })).isInvalidated).toBe(true);
    expect(qc.getQueryState(qk.myListings("a")).isInvalidated).toBe(true);
    expect(qc.getQueryState(qk.drafts()).isInvalidated).toBe(true);
    expect(qc.getQueryData(qk.listing(9)).title).toBe("New");
  });
});
