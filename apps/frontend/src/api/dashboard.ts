import { request } from "./workspace";

export interface PortfolioScope {
  ids: string[];
  benchmark: string | null;
}

export interface SavedView {
  id: string;
  name: string;
  accounts: string[];
  benchmark: string | null;
}

interface Allocation {
  id: string;
  label: string;
  kind: string;
  value: string | null;
  weight: string | null;
}

export interface Overview {
  version: string;
  baseCurrency: string;
  displayCurrency: string;
  asOf: string;
  publishedAt: string;
  accounts: string[];
  allocation: Allocation[];
  byClass: Allocation[];
  indicativeValue: string | null;
  standaloneValue: string | null;
  indicativeNetWorth: string | null;
  publishedNetWorth: string | null;
  netWorthChange: string | null;
  publishedAccountValues: Record<string, string | null>;
  sourceFreshness: {
    kind: "fx" | "stocks" | "funds";
    oldestDay: string | null;
    newestDay: string | null;
    oldestObservedAt: string | null;
    newestObservedAt: string | null;
    missing: number;
    total: number;
    sources: string[];
    status: "not_required" | "overdue" | "unavailable" | "unknown" | "closed" | "current";
  }[];
  latestInputAt: string | null;
  quoteRangeStart: string | null;
  pollAfterSeconds: number;
  notes: string[];
}

export type PortfolioChart = "netWorth" | "twr" | "income";

export interface Performance {
  version: string;
  baseCurrency: string;
  displayCurrency: string;
  start: string;
  end: string;
  gain: string | null;
  twr: string | null;
  mwr: string | null;
  xirr: string | null;
  income: string | null;
  realized: string | null;
  openingValue: string | null;
  closingValue: string | null;
  netWorthClose: string | null;
  netFlows: string | null;
  benchmarkReturn: string | null;
  notes: string[];
  series: { day: string; netWorth: string | null; twr: string | null; gain: string | null }[];
  monthlyIncome: { month: string; value: string | null }[];
}

export interface Intraday {
  version: string;
  displayCurrency: string;
  publishedAt: string;
  windowStart: string;
  points: { at: string; gain: string | null; latestInputAt: string | null; notes: string[] }[];
}

function scopeParams(version: string, scope: PortfolioScope) {
  const params = new URLSearchParams({ version });
  scope.ids.forEach((value) => params.append("accountId", value));
  return params;
}

export const dashboardApi = {
  intraday: (version: string, currency?: "INR" | "USD") => {
    const params = new URLSearchParams({ version });
    if (currency) params.set("currency", currency);
    return request<Intraday>(`/dashboard/intraday?${params}`);
  },
  overview: (version: string, scope: PortfolioScope, currency?: "INR" | "USD") => {
    const params = scopeParams(version, scope);
    if (currency) params.set("currency", currency);
    return request<Overview>(`/dashboard/overview?${params}`);
  },
  performance(
    version: string,
    scope: PortfolioScope,
    start: string,
    end: string,
    includeXirr = false,
    currency?: "INR" | "USD",
  ) {
    const params = scopeParams(version, scope);
    params.set("start", start);
    params.set("end", end);
    if (includeXirr) params.set("includeXirr", "true");
    if (currency) params.set("currency", currency);
    if (scope.benchmark) params.set("benchmark", scope.benchmark);
    return request<Performance>(`/dashboard/performance?${params}`);
  },
  views: () => request<SavedView[]>("/dashboard/views"),
  saveView: (id: string, view: Omit<SavedView, "id">) =>
    request<SavedView>(`/dashboard/views/${id}`, "PUT", view),
  deleteView: (id: string) => request<void>(`/dashboard/views/${id}`, "DELETE"),
};
