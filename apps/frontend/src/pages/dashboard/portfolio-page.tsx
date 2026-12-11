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
  GainAmount,
  Icons,
  IntervalSelector,
  type TimePeriod,
  getInitialIntervalData,
  useDateFormatting,
  useNumberFormatting,
} from "@wealthfolio/ui";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Balance from "./balance";
import { DashboardAccounts, DashboardSavingsGoal } from "./dashboard-summary";

const whole = { ids: [], benchmark: null };

export function PortfolioPage() {
  const { settings } = useSettingsContext();
  const { snapshot, status } = usePortfolioSnapshot();
  const client = useQueryClient();
  const [view, setView] = useState("investments");
  const [period, setPeriod] = useState<TimePeriod>("3M");
  const dates = useDateFormatting();
  const numbers = useNumberFormatting();
  const { isBalanceHidden } = useBalancePrivacy();
  const info = snapshot.data;
  const version = info?.version;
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
    queryKey: ["portfolio-dashboard", "history", version, scope.ids, start, end],
    queryFn: () => dashboardApi.performance(version!, scope, start!, end!),
    enabled: !!version && !!start && !!end && hasScope,
  });
  const overview = useQuery({
    queryKey: ["portfolio-dashboard", "overview", version, scope.ids],
    queryFn: () => dashboardApi.overview(version!, scope),
    enabled: !!version && hasScope,
    refetchInterval: (query) => (query.state.data?.pollAfterSeconds ?? 3600) * 1000,
  });
  const rebuild = useMutation({
    mutationFn: portfolioApi.rebuild,
    onSuccess: () => client.invalidateQueries({ queryKey: ["portfolio", "status"] }),
  });
  const error = overview.error || performance.error;
  useEffect(() => {
    if (
      error instanceof WorkspaceError &&
      error.status === 404 &&
      error.message.includes("version")
    )
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
  }, [client, error]);
  const currency = info?.baseCurrency ?? (settings?.baseCurrency || "USD");
  const stats = performance.data;
  const value = view === "investments" ? overview.data?.indicativeValue : stats?.netWorthClose;
  const gain = stats?.gain == null ? null : Number(stats.gain);
  const twr = stats?.twr == null ? null : Number(stats.twr);
  const chartData =
    stats?.series.map((day) => ({
      date: day.day,
      totalValue: Number(day.netWorth ?? 0),
      netContribution: 0,
      isUnavailable: day.netWorth === null,
      currency,
    })) ?? [];

  return (
    <div className="flex min-h-full flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-4 md:px-8">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <div className="flex flex-wrap gap-2">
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
      <div className="flex gap-1 px-4 pb-3 md:px-8">
        <Button
          aria-pressed={view === "investments"}
          variant={view === "investments" ? "secondary" : "ghost"}
          onClick={() => setView("investments")}
        >
          Investments
        </Button>
        <Button
          aria-pressed={view === "net-worth"}
          variant={view === "net-worth" ? "secondary" : "ghost"}
          onClick={() => setView("net-worth")}
        >
          Net worth
        </Button>
      </div>
      <section aria-label="Portfolio summary" className="px-4 pb-3 md:px-8">
        <div className="flex flex-wrap items-end gap-x-7 gap-y-2">
          <div className="min-w-0">
            <p className="text-muted-foreground text-sm">
              {view === "investments" ? "Indicative investment value" : "Published net worth"}
            </p>
            <div className="flex flex-wrap items-center gap-x-2">
              <Balance
                targetValue={Number(value ?? 0)}
                currency={currency}
                displayCurrency
                isUnavailable={value == null}
                isLoading={
                  snapshot.isPending ||
                  (Boolean(version) &&
                    hasScope &&
                    (view === "investments" ? overview.isPending : performance.isPending))
                }
              />
              <PrivacyToggle variant="ghost" />
            </div>
            <div className="flex min-h-5 flex-wrap items-center gap-x-2 text-sm">
              {stats && view === "investments" && !isBalanceHidden && (
                <div className="flex flex-wrap items-center gap-x-1.5 font-medium">
                  {gain != null && (
                    <GainAmount value={gain} currency={currency} title="Period gain" />
                  )}
                  {twr != null && (
                    <span
                      title="Time-weighted return"
                      className={twr > 0 ? "text-gain" : twr < 0 ? "text-loss" : undefined}
                    >
                      {numbers.formatPercent(twr, { signDisplay: "exceptZero" })}
                    </span>
                  )}
                </div>
              )}
              {start && end && hasScope && (
                <span className="text-muted-foreground">
                  {dates.formatCalendarDateRange(stats?.start ?? start, stats?.end ?? end, {
                    year: "numeric",
                    month: "short",
                    day: "numeric",
                  })}
                </span>
              )}
            </div>
          </div>
          {version && hasScope && (
            <div role="group" aria-label="Chart period" className="max-w-full min-w-0">
              <IntervalSelector value={period} onIntervalSelect={setPeriod} />
            </div>
          )}
        </div>
        {version && !hasScope && (
          <p className="text-muted-foreground text-sm">No published investment accounts.</p>
        )}
        {version && hasScope && value == null && !overview.isPending && !performance.isPending && (
          <p className="text-muted-foreground text-sm">
            Value unavailable.{" "}
            <Link className="underline" to="/health">
              Check data health
            </Link>
            .
          </p>
        )}
        <div
          className={
            status.data?.state === "complete" && !info?.pending
              ? "sr-only"
              : "text-muted-foreground text-sm"
          }
        >
          <PortfolioStatus state={status.data?.state} pending={info?.pending} />
        </div>
        <RequestError
          error={snapshot.error || overview.error || performance.error || rebuild.error}
        />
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
      {chartData.length > 0 && (
        <section aria-label="Portfolio history">
          {isBalanceHidden ? (
            <p className="text-muted-foreground px-4 py-4 text-sm md:px-8">
              Portfolio chart hidden while privacy mode is on.
            </p>
          ) : (
            <div className="from-investments/10 h-56 bg-linear-to-t to-transparent md:h-70">
              <HistoryChart
                data={chartData}
                scaleMode="fit-visible"
                showNetContribution={false}
                color="var(--investments)"
              />
            </div>
          )}
        </section>
      )}
      <div className="grid items-start gap-5 px-4 py-5 md:px-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <DashboardAccounts accounts={activeAccounts} currency={currency} hidden={isBalanceHidden} />
        <DashboardSavingsGoal snapshot={info} hidden={isBalanceHidden} />
      </div>
    </div>
  );
}
