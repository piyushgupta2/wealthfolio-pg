import type { Overview } from "@/api/dashboard";
import { classLabel } from "@/api/planning";
import type { PortfolioSnapshot } from "@/api/portfolio";
import { RenderableChartContainer } from "@/components/renderable-chart-container";
import {
  AmountDisplay,
  DonutChart,
  chartSliceColor,
  useAmountFormatting,
  useDateFormatting,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { Link } from "react-router-dom";
import { Treemap, type TreemapNode } from "recharts";

interface AllocationRow {
  id: string;
  name: string;
  value: number | null;
  href?: string;
}

interface AllocationChartRow extends Record<string, unknown> {
  id: string;
  name: string;
  value: number;
  color: string;
  currency: string;
}

function allocationRows(rows: AllocationRow[], currency: string) {
  const sorted = [...rows].sort(
    (a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.name.localeCompare(b.name),
  );
  const positive = sorted.flatMap<AllocationChartRow>((row, index) =>
    row.value != null && row.value > 0
      ? [{ id: row.id, name: row.name, value: row.value, currency, color: chartSliceColor(index) }]
      : [],
  );
  const values = new Map(positive.map((row) => [row.id, row]));
  const total = positive.reduce((sum, row) => sum + row.value, 0);
  return { sorted, positive, values, total };
}

interface BreakdownProps {
  title: string;
  rows: AllocationRow[];
  currency: string;
  hidden: boolean;
}

function Breakdown({ title, rows, currency, hidden }: BreakdownProps) {
  const numbers = useNumberFormatting();
  const { sorted, positive, values, total } = allocationRows(rows, currency);
  return (
    <section className="workspace-panel min-w-0" aria-label={title}>
      <h3 className="text-sm font-semibold">{title}</h3>
      {rows.length === 0 && (
        <p className="text-muted-foreground mt-2 text-sm">No published values.</p>
      )}
      <div
        className={
          !hidden && positive.length > 0
            ? "xl:grid xl:grid-cols-[minmax(14.75rem,1fr)_minmax(0,1fr)] xl:items-center xl:gap-2"
            : undefined
        }
      >
        {!hidden && positive.length > 0 && (
          <div className="mx-auto w-full max-w-80">
            <DonutChart data={positive} activeIndex={0} />
          </div>
        )}
        {rows.length > 0 && (
          <ul
            aria-label={`${title} values`}
            tabIndex={sorted.length > 5 ? 0 : undefined}
            className="divide-border focus-visible:ring-ring mt-2 max-h-40 min-w-0 divide-y overflow-y-auto rounded-sm pe-1 focus-visible:ring-2"
          >
            {sorted.map((row) => {
              const slice = values.get(row.id);
              return (
                <li
                  key={row.id}
                  className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-baseline gap-x-2 py-1.5 text-xs"
                >
                  <span className="flex min-w-0 items-baseline gap-1.5">
                    {!hidden && slice && (
                      <span
                        aria-hidden
                        className="size-2 shrink-0 rounded-full"
                        style={{ backgroundColor: slice.color }}
                      />
                    )}
                    {row.href ? (
                      <Link to={row.href} className="wrap-anywhere hover:underline">
                        {row.name}
                      </Link>
                    ) : (
                      <span className="wrap-anywhere">{row.name}</span>
                    )}
                  </span>
                  <AmountDisplay
                    value={row.value}
                    currency={currency}
                    isHidden={hidden}
                    className="text-end tabular-nums"
                  />
                  {!hidden && (
                    <span className="text-muted-foreground min-w-9 text-end tabular-nums">
                      {slice ? numbers.formatPercent(slice.value / total) : "—"}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}

type TileProps = Partial<TreemapNode> & { color?: string; currency: string };

function HoldingTile({
  depth,
  name,
  value,
  color,
  currency,
  x = 0,
  y = 0,
  width = 0,
  height = 0,
}: TileProps) {
  const amounts = useAmountFormatting();
  if (depth !== 1 || value == null || !name || width <= 2 || height <= 2) return null;
  const amount = amounts.formatCompactAmount(value, currency);
  const showName = width >= name.length * 8 + 12 && height >= 24;
  const showAmount = showName && width >= amount.length * 7 + 12 && height >= 58;

  return (
    <g>
      <title>{`${name} · ${amounts.formatAmount(value, currency)}`}</title>
      <rect
        x={x + 1}
        y={y + 1}
        width={width - 2}
        height={height - 2}
        rx={4}
        fill={`color-mix(in oklab, ${color ?? "var(--chart-1)"} 36%, var(--card))`}
      />
      {showName && (
        <text
          x={x + width / 2}
          y={y + height / 2 - (showAmount ? 8 : 0)}
          textAnchor="middle"
          dominantBaseline="central"
          className="fill-foreground text-xs font-semibold"
        >
          {name}
        </text>
      )}
      {showAmount && (
        <text
          x={x + width / 2}
          y={y + height / 2 + 9}
          textAnchor="middle"
          dominantBaseline="central"
          className="fill-foreground text-[11px]"
        >
          {amount}
        </text>
      )}
    </g>
  );
}

interface DashboardAllocationProps {
  overview: Overview;
  snapshot: PortfolioSnapshot;
  hidden: boolean;
}

export function DashboardAllocation({ overview, snapshot, hidden }: DashboardAllocationProps) {
  const dates = useDateFormatting();
  const { baseCurrency: currency } = overview;
  const inScope = new Set(overview.accounts);
  const accounts = snapshot.accounts
    .filter((account) => inScope.has(account.accountId))
    .map(({ accountId, name, summary }) => ({
      id: accountId,
      name,
      value: summary.netWorth == null ? null : Number(summary.netWorth),
      href: `/accounts/${encodeURIComponent(accountId)}`,
    }));
  const classes = overview.byClass.map((row) => ({
    id: row.id,
    name: classLabel(row.kind),
    value: row.value == null ? null : Number(row.value),
  }));
  const instruments = overview.allocation
    .filter((row) => row.id !== "cash" && row.id !== "in_transit")
    .map((row) => ({
      id: row.id,
      name: row.label,
      value: row.value == null ? null : Number(row.value),
    }));
  const holdings = allocationRows(instruments, currency);
  return (
    <section
      className="grid min-w-0 gap-3"
      aria-labelledby="insights-allocation-title"
      aria-describedby="allocation-date"
    >
      <div>
        <h2 id="insights-allocation-title" className="text-lg font-semibold">
          Allocation
        </h2>
        <p id="allocation-date" className="text-muted-foreground text-sm">
          Published values as of{" "}
          {dates.formatCalendarDate(overview.asOf, {
            month: "short",
            day: "numeric",
            year: "numeric",
          })}
        </p>
        {!hidden && (
          <p className="text-muted-foreground mt-1 text-xs">
            Charts and shares use known positive values in each breakdown.
          </p>
        )}
      </div>
      <div className="grid min-w-0 gap-3 sm:grid-cols-2">
        <Breakdown title="By account" rows={accounts} currency={currency} hidden={hidden} />
        <Breakdown title="By asset class" rows={classes} currency={currency} hidden={hidden} />
      </div>
      <section className="workspace-panel min-w-0" aria-labelledby="holdings-treemap-title">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h3 id="holdings-treemap-title" className="text-sm font-semibold">
            Holdings treemap
          </h3>
          <Link to="/holdings" className="text-muted-foreground text-xs hover:underline">
            View holdings
          </Link>
        </div>
        {hidden ? (
          <p className="text-muted-foreground mt-2 text-sm">
            Treemap hidden while privacy mode is on.
          </p>
        ) : holdings.positive.length > 0 ? (
          <figure aria-label="Holdings by published market value" className="mt-2">
            <RenderableChartContainer className="h-52 w-full sm:h-72">
              <Treemap
                data={holdings.positive}
                dataKey="value"
                nameKey="name"
                isAnimationActive={false}
                content={(props: TreemapNode) => <HoldingTile {...props} currency={currency} />}
              />
            </RenderableChartContainer>
          </figure>
        ) : (
          <p className="text-muted-foreground mt-2 text-sm">
            No holdings with a positive published value.
          </p>
        )}
        {instruments.length > 0 && (
          <details className="mt-3 text-sm">
            <summary className="focus-visible:ring-ring w-fit cursor-pointer rounded-sm focus-visible:ring-2">
              Published holding values
            </summary>
            <ul className="divide-border mt-2 divide-y">
              {holdings.sorted.map(({ id, name, value }) => (
                <li key={id} className="flex justify-between gap-3 py-1.5">
                  <span className="min-w-0 wrap-anywhere">{name}</span>
                  <AmountDisplay
                    value={value}
                    currency={currency}
                    isHidden={hidden}
                    className="text-end tabular-nums"
                  />
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
    </section>
  );
}
