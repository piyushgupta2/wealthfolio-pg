import { PortfolioStatus } from "@/features/workspace/portfolio-status";
import { dashboardApi } from "@/api/dashboard";
import { portfolioApi } from "@/api/portfolio";
import { HistoryChart } from "@/components/history-chart";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { WorkspaceError } from "@/api/workspace";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { useSettingsContext } from "@/lib/settings-provider";
import { formatDateISO, parseLocalDate } from "@/lib/utils";
import { RequestError } from "@/features/workspace/form-fields";
import { running, usePortfolioSnapshot } from "@/features/workspace/portfolio-snapshot";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button,
  AmountDisplay,
  Icons,
  IntervalSelector,
  type TimePeriod,
  getInitialIntervalData,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Balance from "./balance";
import { DashboardAccounts, DashboardSavingsGoal } from "./dashboard-summary";
import { IntradayChart } from "./intraday-chart";

const whole = { ids: [], benchmark: null };
const periods: readonly TimePeriod[] = ["1D", "1W", "1M", "3M", "6M", "YTD", "1Y", "2Y", "ALL"];

function formatInstant(value: string, timezone?: string | null) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: timezone ?? undefined,
  }).format(new Date(value));
}

export function PortfolioPage() {
  const { settings } = useSettingsContext();
  const { snapshot, status } = usePortfolioSnapshot();
  const client = useQueryClient();
  const [view, setView] = useState("investments");
  const [period, setPeriod] = useState<TimePeriod>("1D");
  const [selectedCurrency, setSelectedCurrency] = useState<"INR" | "USD" | null>(null);
  const numbers = useNumberFormatting();
  const { isBalanceHidden } = useBalancePrivacy();
  const info = snapshot.data;
  const version = info?.version;
  const baseCurrency = info?.baseCurrency ?? settings?.baseCurrency ?? "USD";
  const displayCurrency =
    selectedCurrency ??
    (baseCurrency === "INR" || baseCurrency === "USD" ? baseCurrency : undefined);
  const currency = displayCurrency ?? baseCurrency;
  const activeAccounts = info?.accounts.filter((account) => !account.archived) ?? [];
  const investmentAccounts = activeAccounts.filter(
    (account) => account.accountType === "SECURITIES" || account.accountType === "CRYPTOCURRENCY",
  );
  const end = info?.asOf;
  const range =
    end && period !== "ALL" ? getInitialIntervalData(period, parseLocalDate(end)).range : undefined;
  const rangeStart = range?.from && formatDateISO(range.from);
  const start = rangeStart && info?.start && rangeStart > info.start ? rangeStart : info?.start;
  const hasScope = view === "net-worth" || investmentAccounts.length > 0;
  const scope =
    view === "investments"
      ? { ids: investmentAccounts.map((account) => account.accountId), benchmark: null }
      : whole;
  const performance = useQuery({
    queryKey: ["portfolio-dashboard", "history", version, scope.ids, start, end, displayCurrency],
    queryFn: () => dashboardApi.performance(version!, scope, start!, end!, false, displayCurrency),
    enabled: !!version && !!start && !!end && hasScope,
  });
  const investmentPerformance = useQuery({
    queryKey: [
      "portfolio-dashboard",
      "history",
      version,
      investmentAccounts.map((account) => account.accountId),
      start,
      end,
      displayCurrency,
    ],
    queryFn: () =>
      dashboardApi.performance(
        version!,
        { ids: investmentAccounts.map((account) => account.accountId), benchmark: null },
        start!,
        end!,
        false,
        displayCurrency,
      ),
    enabled: !!version && !!start && !!end && investmentAccounts.length > 0,
  });
  const inceptionSupported =
    !!info?.start &&
    !!end &&
    (parseLocalDate(end).getTime() - parseLocalDate(info.start).getTime()) / 86_400_000 < 3666;
  const inception = useQuery({
    queryKey: [
      "portfolio-dashboard",
      "history",
      version,
      investmentAccounts.map((account) => account.accountId),
      info?.start,
      end,
      displayCurrency,
      "xirr",
    ],
    queryFn: () =>
      dashboardApi.performance(
        version!,
        { ids: investmentAccounts.map((account) => account.accountId), benchmark: null },
        info!.start!,
        end!,
        true,
        displayCurrency,
      ),
    enabled: !!version && inceptionSupported && investmentAccounts.length > 0,
  });
  const overview = useQuery({
    queryKey: ["portfolio-dashboard", "overview", version, whole.ids, displayCurrency],
    queryFn: () => dashboardApi.overview(version!, whole, displayCurrency),
    enabled: !!version,
    refetchInterval: (query) => (query.state.data?.pollAfterSeconds ?? 3600) * 1000,
  });
  const intraday = useQuery({
    queryKey: ["portfolio-dashboard", "intraday", version, displayCurrency],
    queryFn: () => dashboardApi.intraday(version!, displayCurrency),
    enabled: !!version && investmentAccounts.length > 0 && period === "1D",
    refetchInterval: (overview.data?.pollAfterSeconds ?? 3600) * 1000,
  });
  const rebuild = useMutation({
    mutationFn: portfolioApi.rebuild,
    onSuccess: () => client.invalidateQueries({ queryKey: ["portfolio", "status"] }),
  });
  const error =
    overview.error ||
    performance.error ||
    investmentPerformance.error ||
    inception.error ||
    intraday.error;
  useEffect(() => {
    if (
      error instanceof WorkspaceError &&
      error.status === 404 &&
      error.message.includes("version")
    )
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
  }, [client, error]);
  const stats = performance.data;
  const value = overview.data?.indicativeNetWorth;
  const gain =
    investmentPerformance.data?.gain == null ? null : Number(investmentPerformance.data.gain);
  const samples = intraday.data?.points ?? [];
  const latestSample = samples.at(-1);
  const intradayGain = latestSample?.gain == null ? null : Number(latestSample.gain);
  const baseline = intraday.data?.publishedAt;
  const showBaseline = baseline && intraday.data?.windowStart === baseline;
  const intradayPoints = [
    ...(showBaseline && samples.length
      ? [{ at: baseline, gain: samples[0].gain == null ? null : 0 }]
      : []),
    ...samples.map((sample) => ({
      at: sample.at,
      gain: sample.gain == null ? null : Number(sample.gain),
    })),
  ];
  // The published series contains daily closes. It cannot represent the
  // intraday gain since the latest complete valuation.
  const chartData = (view === "investments" && period === "1D" ? [] : (stats?.series ?? [])).map(
    (day) => ({
      date: day.day,
      totalValue: Number((view === "investments" ? day.gain : day.netWorth) ?? 0),
      netContribution: 0,
      isUnavailable: (view === "investments" ? day.gain : day.netWorth) == null,
      currency,
    }),
  );

  const published = overview.data?.publishedNetWorth;
  const change = overview.data?.netWorthChange;
  const publishedAt = info?.publishedAt
    ? formatInstant(info.publishedAt, settings?.timezone)
    : null;

  return (
    <div className="flex min-h-full flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-4 md:px-8">
        <h1 className="text-2xl font-semibold">Portfolio overview</h1>
        <div className="flex flex-wrap gap-2">
          <div role="group" aria-label="Display currency" className="flex gap-1">
            {(["INR", "USD"] as const).map((option) => (
              <Button
                key={option}
                variant={displayCurrency === option ? "secondary" : "ghost"}
                aria-pressed={displayCurrency === option}
                onClick={() => setSelectedCurrency(option)}
              >
                {option}
              </Button>
            ))}
          </div>
          <Button
            variant="outline"
            onClick={() => rebuild.mutate()}
            disabled={
              !settings?.onboardingCompleted || rebuild.isPending || running(status.data?.state)
            }
          >
            Rebuild portfolio
          </Button>
          <Button variant="outline" render={<Link to="/settings/accounts" />}>
            <Icons.Plus /> Accounts
          </Button>
        </div>
      </header>
      <div className="grid gap-6 px-4 pb-4 md:px-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section aria-label="Portfolio summary" className="min-w-0">
          <p className="text-muted-foreground text-sm">Estimated net worth</p>
          <div className="flex flex-wrap items-center gap-x-2">
            <Balance
              targetValue={Number(value ?? 0)}
              currency={currency}
              displayCurrency
              isUnavailable={value == null}
              isLoading={snapshot.isPending || (Boolean(version) && overview.isPending)}
            />
            <PrivacyToggle variant="ghost" />
          </div>
          {version && (
            <div className="text-muted-foreground mt-2 text-sm">
              <p>
                Last complete valuation{" "}
                <AmountDisplay
                  value={published == null ? null : Number(published)}
                  currency={currency}
                  isHidden={isBalanceHidden}
                />
              </p>
              {publishedAt && (
                <p>
                  Published {publishedAt} {settings?.timezone}
                </p>
              )}
            </div>
          )}
          {overview.data?.sourceFreshness && (
            <ul className="mt-5 grid gap-2 text-sm" aria-label="Market data dates">
              {overview.data.sourceFreshness.map((source) => (
                <li key={source.kind} className="text-muted-foreground">
                  <span className="text-foreground font-medium">
                    {source.kind === "fx"
                      ? "FX"
                      : source.kind === "stocks"
                        ? "Stocks"
                        : "Mutual funds"}
                  </span>
                  {" · "}
                  {source.total === 0
                    ? "Not required"
                    : source.oldestObservedAt
                      ? `Observed ${formatInstant(source.oldestObservedAt, settings?.timezone)}${source.newestObservedAt && source.newestObservedAt !== source.oldestObservedAt ? ` to ${formatInstant(source.newestObservedAt, settings?.timezone)}` : ""} ${settings?.timezone ?? ""}`
                      : source.oldestDay
                        ? `Observations from ${source.oldestDay}${source.newestDay !== source.oldestDay ? ` to ${source.newestDay}` : ""}`
                        : "Current observations unavailable"}
                  {source.missing > 0 &&
                    ` · ${source.missing} unavailable or using published values`}
                  {source.sources.length > 0 && ` · ${source.sources.join(", ")}`}
                  {source.status === "overdue" && (
                    <span className="text-amber-600 dark:text-amber-400"> · Update overdue</span>
                  )}
                  {source.status === "closed" && source.kind === "stocks" && " · Market closed"}
                  {source.status === "closed" && source.kind === "fx" && " · Market closed"}
                  {source.status === "unavailable" && " · Observation unavailable"}
                </li>
              ))}
            </ul>
          )}
          <Link className="mt-2 inline-block text-sm underline" to="/health">
            View data health
          </Link>
          {overview.data?.notes.includes("published_display_fx_unavailable") && (
            <p className="text-muted-foreground mt-2 text-sm">
              Published values are unavailable in {currency}. Add the missing exchange rate and
              rebuild the portfolio.
            </p>
          )}
          {overview.data?.notes.includes("published_fx_used_for_display") && (
            <p className="text-muted-foreground mt-2 text-sm">
              The current estimate uses the published exchange rate for display.
            </p>
          )}
          <div className="border-border mt-5 grid gap-2 border-t pt-4 text-sm">
            <div className="flex justify-between gap-3">
              <span>Since last complete valuation</span>
              <AmountDisplay
                value={change == null ? null : Number(change)}
                currency={currency}
                isHidden={isBalanceHidden}
              />
            </div>
            <div className="flex justify-between gap-3">
              <span>Investment gain · {period}</span>
              <AmountDisplay
                value={period === "1D" ? intradayGain : gain}
                currency={currency}
                isHidden={isBalanceHidden}
              />
            </div>
            <div className="flex justify-between gap-3">
              <span>Investment accounts XIRR · since inception</span>
              <span>
                {isBalanceHidden
                  ? "••••"
                  : inception.data?.xirr != null
                    ? numbers.formatPercent(Number(inception.data.xirr))
                    : "Unavailable"}
              </span>
            </div>
          </div>
          <div className="text-muted-foreground mt-3 text-sm">
            <PortfolioStatus state={status.data?.state} pending={info?.pending} />
            <RequestError error={snapshot.error || overview.error || rebuild.error} />
          </div>
          {info && !version && (
            <p className="text-muted-foreground pt-3">
              {settings?.onboardingCompleted ? (
                "Rebuild the portfolio to publish its value and history."
              ) : (
                <Link className="underline" to="/settings">
                  Set your base currency and timezone to get started.
                </Link>
              )}
            </p>
          )}
        </section>
        <section aria-label="Portfolio history" className="min-w-0">
          <div className="flex gap-1 pb-3">
            <Button
              aria-pressed={view === "investments"}
              variant={view === "investments" ? "secondary" : "ghost"}
              onClick={() => setView("investments")}
            >
              Investment gain
            </Button>
            <Button
              aria-pressed={view === "net-worth"}
              variant={view === "net-worth" ? "secondary" : "ghost"}
              onClick={() => setView("net-worth")}
            >
              Net worth
            </Button>
          </div>
          <div className="pb-3">
            <div className="flex flex-wrap items-end gap-x-7 gap-y-2">
              {version && hasScope && (
                <div role="group" aria-label="Chart period" className="max-w-full min-w-0">
                  <IntervalSelector value={period} onIntervalSelect={setPeriod} periods={periods} />
                </div>
              )}
            </div>
            {version && !hasScope && (
              <p className="text-muted-foreground text-sm">No published investment accounts.</p>
            )}
            <RequestError
              error={
                performance.error ||
                investmentPerformance.error ||
                inception.error ||
                intraday.error
              }
            />
          </div>
          {chartData.length > 0 && (
            <div>
              {isBalanceHidden ? (
                <p className="text-muted-foreground px-4 py-4 text-sm md:px-8">
                  Portfolio chart hidden while privacy mode is on.
                </p>
              ) : (
                <>
                  <p className="text-muted-foreground text-sm">
                    Published {view === "investments" ? "investment gain" : "net worth"} from{" "}
                    {chartData[0].date} to {chartData[chartData.length - 1].date}. Latest value{" "}
                    <AmountDisplay
                      value={
                        chartData[chartData.length - 1].isUnavailable
                          ? null
                          : chartData[chartData.length - 1].totalValue
                      }
                      currency={currency}
                    />
                    {chartData.some((point) => point.isUnavailable) &&
                      " · Some dates are unavailable."}
                  </p>
                  <div className="from-investments/10 h-56 bg-linear-to-t to-transparent md:h-70">
                    <HistoryChart
                      data={chartData}
                      scaleMode="fit-visible"
                      showNetContribution={false}
                      color="var(--investments)"
                    />
                  </div>
                </>
              )}
            </div>
          )}
          {view === "investments" && period === "1D" && version && isBalanceHidden && (
            <p className="text-muted-foreground py-4 text-sm">
              Portfolio chart hidden while privacy mode is on.
            </p>
          )}
          {view === "investments" &&
            period === "1D" &&
            !isBalanceHidden &&
            intradayPoints.length > 0 && (
              <>
                <p className="text-muted-foreground text-sm">
                  Investment gain since the last complete valuation, based on published holdings.
                  Latest sample{" "}
                  {latestSample
                    ? formatInstant(latestSample.at, settings?.timezone)
                    : "unavailable"}
                  . Gain <AmountDisplay value={intradayGain} currency={currency} />.
                </p>
                <IntradayChart
                  points={intradayPoints}
                  currency={currency}
                  timezone={settings?.timezone}
                />
              </>
            )}
          {view === "investments" &&
            period === "1D" &&
            version &&
            !isBalanceHidden &&
            intradayPoints.length === 0 && (
              <p className="text-muted-foreground px-4 py-4 text-sm md:px-8">
                Waiting for a quote refresh to record an intraday investment-gain sample.
              </p>
            )}
        </section>
      </div>
      <div className="grid items-start gap-5 px-4 py-5 md:px-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <DashboardAccounts
          accounts={activeAccounts}
          currency={currency}
          hidden={isBalanceHidden}
          values={overview.data?.publishedAccountValues ?? {}}
        />
        <DashboardSavingsGoal snapshot={info} hidden={isBalanceHidden} />
      </div>
    </div>
  );
}
