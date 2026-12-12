import type { PortfolioPosition } from "@/api/portfolio";
import { portfolioApi } from "@/api/portfolio";
import { WorkspaceError } from "@/api/workspace";
import { TickerAvatar } from "@/components/ticker-avatar";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AmountDisplay,
  QuantityDisplay,
  useDateFormatting,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, Search } from "lucide-react";
import { useEffect, useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RequestError } from "./form-fields";

const columns = {
  symbol: "Position",
  quantity: "Units",
  baseUnitPrice: "Price / NAV",
  marketValue: "Market value",
  unrealizedGain: "Unrealized gain/loss",
} as const;

type SortKey = keyof typeof columns;
type SortOrder = "asc" | "desc";

const columnKeys = Object.keys(columns) as SortKey[];

function orderedPositions(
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
      return (Number(a) - Number(b)) * direction || bySymbol;
    });
}

function PositionIdentity({ row }: { row: PortfolioPosition }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span aria-hidden="true" className="shrink-0">
        <TickerAvatar logoUrl={row.logoUrl} />
      </span>
      <div className="min-w-0">
        <p className="truncate font-semibold">{row.symbol}</p>
        <p className="text-muted-foreground truncate text-xs">
          {row.name ?? row.venue ?? row.currency}
        </p>
      </div>
    </div>
  );
}

function PositionAccounts({ row }: { row: PortfolioPosition }) {
  const [params] = useSearchParams();
  const label = row.accounts.length === 1 ? "1 account" : `${row.accounts.length} accounts`;
  return (
    <details className="group">
      <summary
        aria-label={`${row.symbol} held in ${label}`}
        className="text-muted-foreground hover:text-foreground inline-flex min-h-8 cursor-pointer list-none items-center gap-1 rounded focus-visible:outline-2"
      >
        {label}
        <ChevronDown
          className="size-3.5 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <ul className="grid gap-1 pb-1 text-sm">
        {row.accounts.map((account) => (
          <li key={account.id}>
            <Link
              className="underline underline-offset-2"
              to={`/holdings?${new URLSearchParams({ ...Object.fromEntries(params), account: account.id })}`}
            >
              {account.name}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}

function PositionPrice({ row, asOf, hidden }: { row: PortfolioPosition; asOf: string; hidden: boolean }) {
  const dates = useDateFormatting();
  if (row.unitPrice === null || !row.currency) return <span>Price unavailable</span>;
  return (
    <div>
      <PositionMoney value={row.unitPrice} currency={row.currency} hidden={hidden} />{" "}
      <span className="text-muted-foreground text-xs">{row.currency}</span>
      <span className="text-muted-foreground block text-xs">
        {row.priceDay
          ? `${row.priceDay < asOf ? "Carried from" : "Priced"} ${dates.formatCalendarDate(row.priceDay)}`
          : "Price date unavailable"}
      </span>
    </div>
  );
}

function PositionMoney({
  value,
  currency,
  hidden,
  color = false,
}: {
  value: string | null;
  currency: string;
  hidden: boolean;
  color?: boolean;
}) {
  if (!hidden && value === null) return <span aria-label="Unavailable">—</span>;
  return (
    <AmountDisplay
      value={value === null ? null : Number(value)}
      currency={currency}
      isHidden={hidden}
      colorFormat={color && !hidden}
    />
  );
}

function PositionGain({
  row,
  currency,
  hidden,
  inline = false,
}: {
  row: PortfolioPosition;
  currency: string;
  hidden: boolean;
  inline?: boolean;
}) {
  const { formatPercent } = useNumberFormatting();
  return (
    <div className={inline ? "flex flex-wrap justify-end gap-x-1.5" : undefined}>
      <PositionMoney value={row.unrealizedGain} currency={currency} hidden={hidden} color />
      {!hidden && row.unrealizedReturn !== null && (
        <span
          className={`${inline ? "" : "block text-xs "}${Number(row.unrealizedReturn) >= 0 ? "text-gain" : "text-loss"}`}
        >
          {formatPercent(Number(row.unrealizedReturn), { signDisplay: "exceptZero" })}
        </span>
      )}
    </div>
  );
}

export function AllPortfolioPositions({ version, accountId }: { version: string; accountId?: string }) {
  const client = useQueryClient();
  const { isBalanceHidden } = useBalancePrivacy();
  const dateFormatting = useDateFormatting();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const requestedSort = params.get("sort");
  const sort =
    requestedSort && Object.hasOwn(columns, requestedSort)
      ? (requestedSort as SortKey)
      : "marketValue";
  const order =
    params.get("order") === "asc" || (!params.has("order") && sort === "symbol") ? "asc" : "desc";
  const positions = useQuery({
    queryKey: ["portfolio", "all-positions", version, accountId],
    queryFn: () => portfolioApi.positions(version, accountId),
    staleTime: Infinity,
  });

  useEffect(() => {
    if (
      positions.error instanceof WorkspaceError &&
      positions.error.status === 404 &&
      positions.error.message.includes("version is no longer")
    ) {
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
    }
  }, [client, positions.error]);

  const data = positions.data;
  const items = useMemo(
    () => orderedPositions(data?.items ?? [], query, sort, order),
    [data, query, sort, order],
  );

  function changeSort(key: SortKey, nextOrder?: SortOrder) {
    setParams(
      (current) => {
        current.set("sort", key);
        current.set(
          "order",
          nextOrder ??
            (key === sort ? (order === "asc" ? "desc" : "asc") : key === "symbol" ? "asc" : "desc"),
        );
        return current;
      },
      { replace: true },
    );
  }

  return (
    <section
      className="bg-card border-border min-w-0 overflow-hidden rounded-xl border"
      aria-label="Portfolio positions"
    >
      <div className="border-border flex flex-wrap items-start justify-between gap-3 border-b px-4 py-3">
        <div>
          <h2 className="font-semibold">Positions</h2>
          {data && (
            <p className="text-muted-foreground text-xs">
              Held and valued as of {dateFormatting.formatCalendarDate(data.asOf)} · Values in {data.baseCurrency}
            </p>
          )}
        </div>
        <div className="relative w-full sm:w-72">
          <Search
            className="text-muted-foreground pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2"
            aria-hidden="true"
          />
          <Input
            aria-label="Search positions"
            type="search"
            className="ps-9"
            placeholder="Search positions"
            value={query}
            maxLength={100}
            onChange={(event) => {
              const value = event.target.value;
              setParams(
                (current) => {
                  if (value) current.set("q", value);
                  else current.delete("q");
                  return current;
                },
                { replace: true },
              );
            }}
          />
        </div>
      </div>
      {positions.isPending && (
        <p className="p-4" role="status">
          Loading published positions…
        </p>
      )}
      {positions.isError && (
        <div className="grid gap-3 p-4">
          <RequestError error={positions.error} />
          <Button className="w-fit" variant="outline" onClick={() => void positions.refetch()}>
            Retry
          </Button>
        </div>
      )}
      {data && items.length === 0 && (
        <p className="text-muted-foreground p-4" role="status">
          {data.items.length
            ? "No positions match your search."
            : "No published positions in active accounts."}
        </p>
      )}
      {data && items.length > 0 && (
        <>
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-start text-sm">
              <caption className="sr-only">Positions in {accountId ? "the selected account" : "all active accounts"}</caption>
              <thead className="bg-muted/60 text-muted-foreground">
                <tr>
                  {columnKeys.map((key) => {
                    const Icon = key !== sort ? ArrowUpDown : order === "asc" ? ArrowUp : ArrowDown;
                    return (
                      <th
                        key={key}
                        scope="col"
                        className={key === "symbol" ? "px-4 text-start" : "px-3 text-end"}
                        aria-sort={
                          key === sort ? (order === "asc" ? "ascending" : "descending") : undefined
                        }
                      >
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="my-1"
                          onClick={() => changeSort(key)}
                        >
                          {columns[key]} <Icon className="size-3.5" aria-hidden="true" />
                        </Button>
                      </th>
                    );
                  })}
                  <th scope="col" className="px-4 text-start">
                    Accounts
                  </th>
                </tr>
              </thead>
              <tbody className="divide-border divide-y">
                {items.map((row) => (
                  <tr key={row.assetId} className="hover:bg-muted/30 align-top">
                    <th scope="row" className="px-4 py-3 text-start">
                      <PositionIdentity row={row} />
                    </th>
                    <td className="px-3 py-3 text-end tabular-nums">
                      <QuantityDisplay value={Number(row.quantity)} isHidden={isBalanceHidden} />
                    </td>
                    <td className="px-3 py-3 text-end tabular-nums">
                      <PositionPrice row={row} asOf={data.asOf} hidden={isBalanceHidden} />
                    </td>
                    <td className="px-3 py-3 text-end font-medium tabular-nums">
                      <PositionMoney
                        value={row.marketValue}
                        currency={data.baseCurrency}
                        hidden={isBalanceHidden}
                      />
                    </td>
                    <td className="px-3 py-3 text-end tabular-nums">
                      <PositionGain
                        row={row}
                        currency={data.baseCurrency}
                        hidden={isBalanceHidden}
                      />
                    </td>
                    <td className="px-4 py-2">
                      <PositionAccounts row={row} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="md:hidden">
            <div className="border-border flex items-end gap-2 border-b px-3 py-2">
              <div className="grid min-w-0 flex-1 gap-1">
                <label htmlFor="portfolio-position-sort" className="text-muted-foreground text-xs">
                  Sort by
                </label>
                <select
                  id="portfolio-position-sort"
                  className="workspace-field"
                  value={sort}
                  onChange={(event) => changeSort(event.target.value as SortKey)}
                >
                  {columnKeys.map((key) => (
                    <option key={key} value={key}>
                      {columns[key]}
                    </option>
                  ))}
                </select>
              </div>
              <Button
                variant="outline"
                size="icon"
                type="button"
                aria-label={order === "asc" ? "Sort descending" : "Sort ascending"}
                onClick={() => changeSort(sort, order === "asc" ? "desc" : "asc")}
              >
                {order === "asc" ? (
                  <ArrowUp aria-hidden="true" />
                ) : (
                  <ArrowDown aria-hidden="true" />
                )}
              </Button>
            </div>
            <ul aria-label="Position cards" className="divide-border divide-y px-3">
              {items.map((row) => (
                <li className="grid min-w-0 gap-1.5 py-2.5 text-sm" key={row.assetId}>
                  <div className="flex items-start justify-between gap-2">
                    <PositionIdentity row={row} />
                    <div className="text-end">
                      <p className="font-semibold">
                        <span className="sr-only">Market value </span>
                        <PositionMoney
                          value={row.marketValue}
                          currency={data.baseCurrency}
                          hidden={isBalanceHidden}
                        />
                      </p>
                      <div className="text-xs">
                        <span className="sr-only">Unrealized gain or loss </span>
                        <PositionGain
                          row={row}
                          currency={data.baseCurrency}
                          hidden={isBalanceHidden}
                          inline
                        />
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
                    <dl className="flex flex-wrap gap-x-2 gap-y-1">
                      <div className="flex gap-1">
                        <dt className="text-muted-foreground">Units</dt>
                        <dd>
                          <QuantityDisplay
                            value={Number(row.quantity)}
                            isHidden={isBalanceHidden}
                          />
                        </dd>
                      </div>
                      <div className="flex gap-1">
                        <dt className="text-muted-foreground">Price</dt>
                        <dd>
                          <PositionPrice row={row} asOf={data.asOf} hidden={isBalanceHidden} />
                        </dd>
                      </div>
                    </dl>
                    <PositionAccounts row={row} />
                  </div>
                </li>
              ))}
            </ul>
          </div>
          <p className="text-muted-foreground border-border border-t px-4 py-2 text-xs">
            Price sorts in {data.baseCurrency}. Gain/loss uses published exchange rates and excludes
            historical currency gains.
          </p>
        </>
      )}
    </section>
  );
}
