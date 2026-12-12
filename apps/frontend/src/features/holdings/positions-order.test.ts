import type { PortfolioPosition } from "@/api/portfolio";
import { expect, it } from "vitest";
import { orderedPositions } from "./positions-order";

function position(symbol: string, marketValue: string | null): PortfolioPosition {
  return {
    assetId: symbol,
    symbol,
    name: null,
    logoUrl: null,
    venue: null,
    kind: "EQUITY",
    currency: "INR",
    quantity: "1",
    unitPrice: marketValue,
    priceDay: null,
    baseUnitPrice: marketValue,
    marketValue,
    unrealizedGain: marketValue,
    unrealizedReturn: null,
    accounts: [],
  };
}

it("sorts precise position values without collapsing them into floating point ties", () => {
  const rows = [
    position("A", "9007199254740993.00001"),
    position("Z", "9007199254740993.00000"),
    position("B", "-0.000000000000000000000000003"),
    position("C", "-0.000000000000000000000000004"),
    position("D", "-0.000"),
    position("E", "0"),
    position("F", null),
  ];

  expect(orderedPositions(rows, "", "marketValue", "asc").map((row) => row.symbol)).toEqual([
    "C",
    "B",
    "D",
    "E",
    "Z",
    "A",
    "F",
  ]);
  expect(orderedPositions(rows, "", "marketValue", "desc").map((row) => row.symbol)).toEqual([
    "A",
    "Z",
    "D",
    "E",
    "B",
    "C",
    "F",
  ]);
});
