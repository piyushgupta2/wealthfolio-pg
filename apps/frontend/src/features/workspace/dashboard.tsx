import { PortfolioStatus } from "@/features/workspace/portfolio-status";
import { formatDateISO, parseLocalDate } from "@/lib/utils";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import {
  dashboardApi,
  type PortfolioChart,
  type PortfolioScope,
  type SavedView,
} from "@/api/dashboard";
import { ledgerApi } from "@/api/ledger";
import { portfolioApi, type PortfolioSnapshot } from "@/api/portfolio";
import { WorkspaceError } from "@/api/workspace";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  IntervalSelector,
  type TimePeriod,
  getInitialIntervalData,
  useAmountFormatting,
  useDateFormatting,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { lazy, Suspense, useEffect, useState } from "react";
import { DashboardAllocation } from "./dashboard-allocation";
import { Field, RequestError } from "./form-fields";
import { running, usePortfolioSnapshot } from "./portfolio-snapshot";

const allAccounts: PortfolioScope = { ids: [], benchmark: null };
const analysisViews = [
  { chart: "twr", label: "Performance" },
  { chart: "income", label: "Income" },
  { chart: "netWorth", label: "Net worth" },
  { chart: "allocation", label: "Allocation" },
] as const;
const titleCase = (text: string) =>
  text.replaceAll("_", " ").replace(/^./, (first) => first.toUpperCase());
const ValueChart = lazy(() =>
  import("./dashboard-chart").then(({ ValueChart }) => ({ default: ValueChart })),
);

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-muted/35 min-w-0 rounded-lg px-3 py-2.5">
      <dt className="text-muted-foreground text-xs">{label}</dt>
      <dd className="mt-1 text-base font-semibold wrap-anywhere tabular-nums sm:text-lg">
        {value}
      </dd>
    </div>
  );
}

function ViewEditor({
  snapshot,
  selected,
  done,
}: {
  snapshot: PortfolioSnapshot;
  selected?: SavedView;
  done: (id?: string) => void;
}) {
  const query = useQueryClient();
  const [id] = useState(() => selected?.id ?? crypto.randomUUID());
  const [name, setName] = useState(selected?.name ?? "");
  const [accounts, setAccounts] = useState(
    selected?.accounts ??
      snapshot.accounts.filter((row) => !row.archived).map((row) => row.accountId),
  );
  const [benchmark, setBenchmark] = useState(selected?.benchmark ?? "");
  const assets = useQuery({ queryKey: ["ledger-assets", ""], queryFn: () => ledgerApi.assets("") });
  const save = useMutation({
    mutationFn: () => dashboardApi.saveView(id, { name, accounts, benchmark: benchmark || null }),
    onSuccess: async () => {
      await query.invalidateQueries({ queryKey: ["dashboard", "views"] });
      done(id);
    },
  });
  const remove = useMutation({
    mutationFn: () => dashboardApi.deleteView(id),
    onSuccess: async () => {
      await query.invalidateQueries({ queryKey: ["dashboard", "views"] });
      done();
    },
  });
  return (
    <section className="workspace-panel grid gap-4" aria-label="Saved portfolio view">
      <form
        className="grid gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="view-name" label="View name">
            <Input
              id="view-name"
              value={name}
              required
              maxLength={64}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field id="view-benchmark" label="Price benchmark">
            <select
              id="view-benchmark"
              className="workspace-field"
              value={benchmark}
              onChange={(event) => setBenchmark(event.target.value)}
            >
              <option value="">No benchmark</option>
              {benchmark && !assets.data?.some((item) => item.id === benchmark) && (
                <option value={benchmark}>{benchmark}</option>
              )}
              {assets.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.symbol}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-sm font-medium">Accounts in this view</legend>
          {snapshot.accounts.map((row) => (
            <label key={row.accountId} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={accounts.includes(row.accountId)}
                onChange={(event) => {
                  setAccounts((current) =>
                    event.target.checked
                      ? [...current, row.accountId]
                      : current.filter((id) => id !== row.accountId),
                  );
                }}
              />
              {row.name}
              {row.archived ? " (archived)" : ""}
            </label>
          ))}
        </fieldset>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!accounts.length || save.isPending}>
            Save view
          </Button>
          <Button variant="outline" onClick={() => done(selected?.id)}>
            Cancel
          </Button>
          {selected && (
            <Button
              variant="outline"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm("Delete this saved view?")) remove.mutate();
              }}
            >
              Delete view
            </Button>
          )}
        </div>
      </form>
      <RequestError error={save.error || remove.error || assets.error} />
    </section>
  );
}

function Analyses({ snapshot, scope, scopeLabel }: { snapshot: PortfolioSnapshot; scope: PortfolioScope; scopeLabel: string }) {
  const client = useQueryClient();
  const [period, setPeriod] = useState<TimePeriod>("3M");
  const [chart, setChart] = useState<PortfolioChart | "allocation">("twr");
  const dates = useDateFormatting();
  const amounts = useAmountFormatting();
  const numbers = useNumberFormatting();
  const end = snapshot.asOf ?? "";
  const range =
    end && period !== "ALL" ? getInitialIntervalData(period, parseLocalDate(end)).range : undefined;
  const start = range?.from ? formatDateISO(range.from) : (snapshot.start ?? end);
  const version = snapshot.version ?? "";
  const overview = useQuery({
    queryKey: ["dashboard", version, "overview", scope.ids],
    queryFn: () => dashboardApi.overview(version, scope),
    refetchInterval: (query) => (query.state.data?.pollAfterSeconds ?? 3600) * 1000,
  });
  const performance = useQuery({
    queryKey: ["dashboard", version, "performance", scope, start, end],
    queryFn: () => dashboardApi.performance(version, scope, start, end),
    enabled: chart !== "allocation" && Boolean(start && end),
  });
  const inception = useQuery({
    queryKey: ["dashboard", version, "xirr", scope.ids, snapshot.start, end],
    queryFn: () => dashboardApi.performance(version, { ids: scope.ids, benchmark: null }, snapshot.start!, end, true),
    enabled: chart === "twr" && Boolean(snapshot.start && end) &&
      (parseLocalDate(end).getTime() - parseLocalDate(snapshot.start!).getTime()) / 86_400_000 < 3666,
  });
  const error = overview.error || performance.error || inception.error;
  useEffect(() => {
    if (
      error instanceof WorkspaceError &&
      error.status === 404 &&
      error.message.includes("version is no longer")
    ) {
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
    }
  }, [client, error]);
  const stats = performance.data;
  const current = overview.data;
  const currency = snapshot.baseCurrency ?? "USD";
  const { isBalanceHidden } = useBalancePrivacy();
  const displayMoney = (value?: string | number | null) =>
    value == null
      ? "Unavailable"
      : isBalanceHidden
        ? "Hidden"
        : amounts.formatAmount(value, currency);
  const displayPercent = (value?: string | null) =>
    value == null ? "Unavailable" : isBalanceHidden ? "Hidden" : numbers.formatPercent(Number(value), { digits: 2 });
  const notes = [
    ...new Set([...(stats?.notes ?? []), ...(chart === "netWorth" ? (current?.notes ?? []) : [])]),
  ];
  const label = analysisViews.find((view) => view.chart === chart)?.label;
  const monthlyIncome = stats?.monthlyIncome ?? [];
  const averageIncome =
    stats?.income != null &&
    monthlyIncome.length > 0 &&
    monthlyIncome.every((row) => row.value !== null)
      ? Number(stats.income) / monthlyIncome.length
      : null;

  return (
    <>
      <div className="flex min-w-0 flex-wrap items-center gap-x-5 gap-y-2">
        <div role="group" aria-label="Insights view" className="flex flex-wrap gap-1">
          {analysisViews.map((view) => (
            <Button
              key={view.chart}
              size="sm"
              variant={chart === view.chart ? "secondary" : "ghost"}
              aria-pressed={chart === view.chart}
              onClick={() => setChart(view.chart)}
            >
              {view.label}
            </Button>
          ))}
        </div>
        {chart !== "allocation" && (
          <div role="group" aria-label="Chart period" className="max-w-full min-w-0">
            <IntervalSelector value={period} onIntervalSelect={setPeriod} />
          </div>
        )}
      </div>
      {chart === "allocation" ? (
        <>
          <p className="text-muted-foreground text-sm">
            {scopeLabel} · Published {snapshot.asOf ? dates.formatCalendarDate(snapshot.asOf) : "date unavailable"}
          </p>
          <RequestError error={overview.error} />
          {overview.isPending && <p role="status">Loading published allocation…</p>}
          {current && (
            <DashboardAllocation overview={current} snapshot={snapshot} hidden={isBalanceHidden} />
          )}
        </>
      ) : (
        <section
          className="workspace-panel grid min-w-0 gap-4"
          aria-labelledby="insights-analysis-title"
          aria-describedby={stats ? "insights-effective-period" : undefined}
        >
          <div>
            <h2 id="insights-analysis-title" className="text-lg font-semibold">
              {label}
            </h2>
            {stats && (
              <p
                id="insights-effective-period"
                className="text-muted-foreground text-sm"
                role="status"
              >
                {dates.formatCalendarDateRange(stats.start, stats.end, {
                  month: "short",
                  day: "numeric",
                  year: "numeric",
                })}
                {" · "}{scopeLabel} · Published {snapshot.asOf ? dates.formatCalendarDate(snapshot.asOf) : "date unavailable"}
                {stats.start > start && " · Published history starts after the requested date"}
              </p>
            )}
          </div>
          <RequestError error={performance.error || inception.error || (chart === "netWorth" && overview.error)} />
          {performance.isPending && <p role="status">Loading portfolio history…</p>}
          {stats && (
            <>
              <dl
                aria-label={`${label} metrics`}
                aria-describedby="insights-effective-period"
                className="grid min-w-0 grid-cols-2 gap-2 lg:grid-cols-4"
              >
                {chart === "twr" && (
                  <>
                    <Stat label="Investment gain · excluding external flows" value={displayMoney(stats.gain)} />
                    <Stat label="Time-weighted return · selected period" value={displayPercent(stats.twr)} />
                    <Stat label="XIRR · since inception" value={displayPercent(inception.data?.xirr)} />
                    {scope.benchmark && (
                      <Stat
                        label="Benchmark price return"
                        value={displayPercent(stats.benchmarkReturn)}
                      />
                    )}
                  </>
                )}
                {chart === "income" && (
                  <>
                    <Stat label="Investment income" value={displayMoney(stats.income)} />
                    <Stat label="Monthly average" value={displayMoney(averageIncome)} />
                  </>
                )}
                {chart === "netWorth" && (
                  <>
                    <Stat label="Published net worth" value={displayMoney(stats.netWorthClose)} />
                    {current && (
                      <Stat
                        label="Indicative account value"
                        value={displayMoney(current.indicativeValue)}
                      />
                    )}
                    {current?.standaloneValue != null && (
                      <Stat
                        label="Assets less loans"
                        value={displayMoney(current.standaloneValue)}
                      />
                    )}
                    {current && (
                      <Stat
                        label="Quote range"
                        value={
                          current.latestInputAt && current.quoteRangeStart
                            ? dates.formatCalendarDateRange(
                                current.quoteRangeStart.slice(0, 10),
                                current.latestInputAt.slice(0, 10),
                              )
                            : "Published values"
                        }
                      />
                    )}
                  </>
                )}
              </dl>
              {isBalanceHidden ? (
                <p className="text-muted-foreground text-sm">
                  Chart hidden while privacy mode is on.
                </p>
              ) : (
                <Suspense fallback={<p role="status">Loading chart…</p>}>
                  <ValueChart data={stats} type={chart === "twr" ? "gain" : chart} periodId="insights-effective-period" />
                </Suspense>
              )}
              {chart === "twr" && (
                <dl
                  aria-label="Additional performance metrics"
                  aria-describedby="insights-effective-period"
                  className="grid grid-cols-2 gap-2 lg:grid-cols-4"
                >
                  <Stat label="Realized gain" value={displayMoney(stats.realized)} />
                  <Stat label="Net external flows" value={displayMoney(stats.netFlows)} />
                </dl>
              )}
            </>
          )}
          {notes.length > 0 && (
            <ul className="text-muted-foreground text-xs">
              {notes.map((note) => (
                <li key={note}>
                  {note === "carried_price"
                    ? "Some prices were carried forward from an earlier date."
                    : note === "carried_fx"
                      ? "Some exchange rates were carried forward from an earlier date."
                      : titleCase(note)}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}

export function Dashboard() {
  useEffect(() => {
    const previous = document.title;
    document.title = "Insights · Wealthfolio";
    return () => {
      document.title = previous;
    };
  }, []);
  const client = useQueryClient();
  const { snapshot, status } = usePortfolioSnapshot();
  const views = useQuery({ queryKey: ["dashboard", "views"], queryFn: dashboardApi.views });
  const [viewId, setViewId] = useState("");
  const [editor, setEditor] = useState<"new" | "edit" | null>(null);
  const current = views.data?.find((view) => view.id === viewId);
  const scope = current ? { ids: current.accounts, benchmark: current.benchmark } : allAccounts;
  const data = snapshot.data;
  const rebuild = useMutation({
    mutationFn: portfolioApi.rebuild,
    onSuccess: () => client.invalidateQueries({ queryKey: ["portfolio", "status"] }),
  });
  return (
    <div className="grid gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="workspace-title">Insights</h1>
        <div className="flex items-center gap-2">
          <PrivacyToggle variant="ghost" />
          <Button
            size="sm"
            variant="outline"
            disabled={rebuild.isPending || running(status.data?.state)}
            onClick={() => rebuild.mutate()}
          >
            Rebuild portfolio
          </Button>
        </div>
      </header>
      <div
        className={status.data?.state === "complete" && !data?.pending ? "sr-only" : "empty:hidden"}
      >
        <PortfolioStatus state={status.data?.state} pending={data?.pending} />
      </div>
      <RequestError error={snapshot.error || status.error || rebuild.error || views.error} />
      {data?.version ? (
        <>
          <section className="flex flex-wrap items-end gap-2" aria-label="Portfolio scope">
            <Field id="dashboard-view" label="Portfolio view">
              <select
                id="dashboard-view"
                className="workspace-field"
                value={viewId}
                onChange={(event) => {
                  setViewId(event.target.value);
                  setEditor(null);
                }}
              >
                <option value="">Whole portfolio</option>
                {views.data?.map((view) => (
                  <option key={view.id} value={view.id}>
                    {view.name}
                  </option>
                ))}
              </select>
            </Field>
            <Button size="sm" variant="outline" onClick={() => setEditor("new")}>
              New view
            </Button>
            {current && (
              <Button size="sm" variant="outline" onClick={() => setEditor("edit")}>
                Edit view
              </Button>
            )}
            {data.publishedAt && (
              <p className="text-muted-foreground self-center text-sm">
                Published {new Date(data.publishedAt).toLocaleString()}
              </p>
            )}
          </section>
          {editor && (
            <ViewEditor
              key={editor === "edit" ? current?.id : "new"}
              snapshot={data}
              selected={editor === "edit" ? current : undefined}
              done={(id) => {
                setViewId(id ?? "");
                setEditor(null);
              }}
            />
          )}
          <Analyses snapshot={data} scope={scope} scopeLabel={current?.name ?? "Whole portfolio"} />
        </>
      ) : (
        data && <p>Publish a portfolio version to see net worth, returns, and allocation.</p>
      )}
    </div>
  );
}
