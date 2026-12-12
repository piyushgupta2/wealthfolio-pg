import { describe, expect, it } from "vitest";
import { marketPollInterval, portfolioQueries } from "./queries";

describe("portfolio query identity", () => {
  it("shares overview keys only for equivalent requests", () => {
    const key = portfolioQueries.overview("v1", { ids: ["b", "a"], benchmark: null }, "INR").queryKey;
    expect(portfolioQueries.overview("v1", { ids: ["a", "b"], benchmark: "unused" }, "INR").queryKey).toEqual(key);
    expect(portfolioQueries.overview("v1", { ids: ["a"], benchmark: null }, "INR").queryKey).not.toEqual(key);
    expect(portfolioQueries.overview("v1", { ids: ["a", "b"], benchmark: null }, "USD").queryKey).not.toEqual(key);
    expect(portfolioQueries.overview("v2", { ids: ["a", "b"], benchmark: null }, "INR").queryKey).not.toEqual(key);
    expect(portfolioQueries.overview(undefined).enabled).toBe(false);
  });

  it("distinguishes history ranges, benchmarks, and XIRR inclusion", () => {
    const scope = { ids: ["a"], benchmark: null };
    const key = portfolioQueries.performance("v1", scope, "2026-01-01", "2026-12-12").queryKey;
    expect(portfolioQueries.performance("v1", scope, "2026-01-02", "2026-12-12").queryKey).not.toEqual(key);
    expect(portfolioQueries.performance("v1", { ...scope, benchmark: "b" }, "2026-01-01", "2026-12-12").queryKey).not.toEqual(key);
    expect(portfolioQueries.performance("v1", scope, "2026-01-01", "2026-12-12", true).queryKey).not.toEqual(key);
    expect(portfolioQueries.performance("v1", scope, undefined, "2026-12-12").enabled).toBe(false);
  });

  it("uses the server market polling cadence with the existing default", () => {
    expect(marketPollInterval({ state: {} })).toBe(3_600_000);
    expect(marketPollInterval({ state: { data: { pollAfterSeconds: 300 } } })).toBe(300_000);
  });
});
