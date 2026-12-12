import { dashboardApi, type PortfolioScope } from "@/api/dashboard";
import { portfolioApi } from "@/api/portfolio";
import { queryOptions } from "@tanstack/react-query";

export const portfolioKeys = {
  snapshot: ["portfolio", "snapshot"] as const,
  status: ["portfolio", "status"] as const,
};

type Currency = "INR" | "USD";
export const allAccounts: PortfolioScope = { ids: [], benchmark: null };

function accountIds(ids: string[]) {
  return [...new Set(ids)].sort();
}

export const portfolioQueries = {
  overview(version: string | null | undefined, scope = allAccounts, currency?: Currency) {
    const ids = accountIds(scope.ids);
    return queryOptions({
      queryKey: ["dashboard", version, "overview", ids, currency] as const,
      queryFn: () => dashboardApi.overview(version!, { ids, benchmark: null }, currency),
      enabled: Boolean(version),
    });
  },
  performance(
    version: string | null | undefined,
    scope: PortfolioScope,
    start: string | null | undefined,
    end: string | null | undefined,
    includeXirr = false,
    currency?: Currency,
  ) {
    const ids = accountIds(scope.ids);
    return queryOptions({
      queryKey: ["dashboard", version, "performance", ids, scope.benchmark, start, end, includeXirr, currency] as const,
      queryFn: () => dashboardApi.performance(version!, { ...scope, ids }, start!, end!, includeXirr, currency),
      enabled: Boolean(version && start && end),
    });
  },
  intraday(version: string | null | undefined, currency?: Currency) {
    return queryOptions({
      queryKey: ["dashboard", version, "intraday", currency] as const,
      queryFn: () => dashboardApi.intraday(version!, currency),
      enabled: Boolean(version),
    });
  },
  snapshot: queryOptions({
    queryKey: portfolioKeys.snapshot,
    queryFn: () => portfolioApi.snapshot(),
    refetchInterval: 60_000,
  }),
  views: queryOptions({ queryKey: ["dashboard", "views"] as const, queryFn: dashboardApi.views }),
};

export function marketPollInterval(query: { state: { data?: { pollAfterSeconds: number } } }) {
  return (query.state.data?.pollAfterSeconds ?? 3600) * 1000;
}
