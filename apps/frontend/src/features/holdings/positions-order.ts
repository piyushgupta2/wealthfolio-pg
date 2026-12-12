import type { PortfolioPosition } from "@/api/portfolio";

export type SortKey = "symbol" | "quantity" | "baseUnitPrice" | "marketValue" | "unrealizedGain";
export type SortOrder = "asc" | "desc";

function decimalParts(value: string) {
  const negative = value.startsWith("-");
  const [whole, decimal = ""] = (negative ? value.slice(1) : value).split(".");
  const integer = whole.replace(/^0+/, "");
  const fraction = decimal.replace(/0+$/, "");
  return { integer, fraction, negative: negative && Boolean(integer || fraction) };
}

function compareDigits(left: string, right: string) {
  return left === right ? 0 : left < right ? -1 : 1;
}

// API amounts are plain decimal strings. Integer length and digit order retain
// distinctions that would be rounded away by a JavaScript Number.
function compareDecimal(left: string, right: string) {
  const a = decimalParts(left);
  const b = decimalParts(right);
  if (a.negative !== b.negative) return a.negative ? -1 : 1;
  const magnitude =
    a.integer.length - b.integer.length ||
    compareDigits(a.integer, b.integer) ||
    compareDigits(a.fraction, b.fraction);
  return a.negative ? -magnitude : magnitude;
}

export function orderedPositions(
  rows: PortfolioPosition[],
  search: string,
  sort: SortKey,
  order: SortOrder,
) {
  const terms = search.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const direction = order === "asc" ? 1 : -1;
  return rows
    .filter((row) => {
      const haystack = [
        row.symbol,
        row.name,
        row.venue,
        ...row.accounts.map((account) => account.name),
      ]
        .filter(Boolean)
        .join(" ")
        .toLocaleLowerCase();
      return terms.every((term) => haystack.includes(term));
    })
    .sort((left, right) => {
      const bySymbol =
        left.symbol.localeCompare(right.symbol) || left.assetId.localeCompare(right.assetId);
      if (sort === "symbol") return direction * bySymbol;
      const a = left[sort],
        b = right[sort];
      if (a === null || b === null) return a === b ? bySymbol : a === null ? 1 : -1;
      return compareDecimal(a, b) * direction || bySymbol;
    });
}
