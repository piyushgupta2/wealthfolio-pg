import {
  getCoreRowModel,
  useReactTable,
  type CellContext,
  type ColumnDef,
  type HeaderContext,
  type RowData,
} from "@tanstack/react-table";
import type { PortfolioPosition } from "@/api/portfolio";
import { portfolioApi } from "@/api/portfolio";
import { TickerAvatar } from "@/components/ticker-avatar";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { useQuery } from "@tanstack/react-query";
import {
  AmountDisplay,
  DataTableContent,
  QuantityDisplay,
  useDateFormatting,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, Search } from "lucide-react";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RequestError } from "@/features/workspace/form-fields";
import { useRecoverPublication } from "@/features/portfolio/publication";
import { orderedPositions, type SortKey, type SortOrder } from "./positions-order";

const columns = {
  symbol: "Position",
  quantity: "Units",
  baseUnitPrice: "Price / NAV",
  marketValue: "Market value",
  unrealizedGain: "Unrealized gain/loss",
} as const satisfies Record<SortKey, string>;

const columnKeys = Object.keys(columns) as SortKey[];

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

function PositionPrice({
  row,
  asOf,
  hidden,
}: {
  row: PortfolioPosition;
  asOf: string;
  hidden: boolean;
}) {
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

export function AllPortfolioPositions({
  version,
  accountId,
}: {
  version: string;
  accountId?: string;
}) {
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

  useRecoverPublication(positions.error);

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
              Held and valued as of {dateFormatting.formatCalendarDate(data.asOf)} · Values in{" "}
              {data.baseCurrency}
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
          <PositionsTable
            items={items}
            sort={sort}
            order={order}
            changeSort={changeSort}
            accountId={accountId}
            asOf={data.asOf}
            currency={data.baseCurrency}
            hidden={isBalanceHidden}
          />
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

interface PositionTablePresentation {
  sort: SortKey;
  order: SortOrder;
  changeSort: (key: SortKey) => void;
  asOf: string;
  currency: string;
  hidden: boolean;
}

declare module "@tanstack/react-table" {
  interface TableMeta<TData extends RowData> {
    positions?: PositionTablePresentation;
  }
}

function PositionSortHeader({ column, table }: HeaderContext<PortfolioPosition, unknown>) {
  const key = column.id as SortKey;
  const presentation = table.options.meta?.positions;
  if (!presentation) return null;
  const { sort, order, changeSort } = presentation;
  const Icon = key !== sort ? ArrowUpDown : order === "asc" ? ArrowUp : ArrowDown;
  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      className="my-1"
      onClick={() => changeSort(key)}
    >
      {columns[key]} <Icon className="size-3.5" aria-hidden="true" />
    </Button>
  );
}

function PositionTableCell({ column, row, table }: CellContext<PortfolioPosition, unknown>) {
  const position = row.original;
  const presentation = table.options.meta?.positions;
  if (!presentation) return null;
  const { asOf, currency, hidden } = presentation;
  switch (column.id) {
    case "symbol":
      return <PositionIdentity row={position} />;
    case "quantity":
      return <QuantityDisplay value={Number(position.quantity)} isHidden={hidden} />;
    case "baseUnitPrice":
      return <PositionPrice row={position} asOf={asOf} hidden={hidden} />;
    case "marketValue":
      return <PositionMoney value={position.marketValue} currency={currency} hidden={hidden} />;
    case "unrealizedGain":
      return <PositionGain row={position} currency={currency} hidden={hidden} />;
    case "accounts":
      return <PositionAccounts row={position} />;
    default:
      return null;
  }
}

function PositionsTable({
  items,
  accountId,
  ...presentation
}: PositionTablePresentation & {
  items: PortfolioPosition[];
  accountId?: string;
}) {
  const { sort, order } = presentation;
  const tableColumns: ColumnDef<PortfolioPosition>[] = columnKeys.map((key) => ({
    id: key,
    header: PositionSortHeader,
    cell: PositionTableCell,
    meta: {
      tableHeader: {
        scope: "col",
        className:
          key === "symbol" ? "h-auto px-4 font-semibold" : "h-auto px-3 text-end font-semibold",
        "aria-sort": key === sort ? (order === "asc" ? "ascending" : "descending") : undefined,
      },
      tableCell: {
        rowHeader: key === "symbol",
        className:
          key === "symbol"
            ? "h-auto px-4 py-3 align-top font-semibold"
            : key === "marketValue"
              ? "px-3 py-3 text-end align-top font-medium tabular-nums"
              : "px-3 py-3 text-end align-top tabular-nums",
      },
    },
  }));
  tableColumns.push({
    id: "accounts",
    header: "Accounts",
    cell: PositionTableCell,
    meta: {
      tableHeader: { scope: "col", className: "h-auto px-4 font-semibold" },
      tableCell: { className: "px-4 py-2 align-top" },
    },
  });
  const table = useReactTable({
    data: items,
    columns: tableColumns,
    getRowId: (row) => row.assetId,
    getCoreRowModel: getCoreRowModel(),
    meta: { positions: presentation },
  });

  return (
    <div className="hidden md:block">
      <DataTableContent
        table={table}
        caption={`Positions in ${accountId ? "the selected account" : "all active accounts"}`}
        headerClassName="bg-muted/60 text-muted-foreground"
        bodyClassName="divide-border divide-y"
        rowClassName="hover:bg-muted/30 align-top"
      />
    </div>
  );
}
