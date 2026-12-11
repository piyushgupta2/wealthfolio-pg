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
  asOf: string;
  publishedAt: string;
  accounts: string[];
  allocation: Allocation[];
  byClass: Allocation[];
  indicativeValue: string | null;
  standaloneValue: string | null;
  latestInputAt: string | null;
  quoteRangeStart: string | null;
  pollAfterSeconds: number;
  notes: string[];
}

export type PortfolioChart = "netWorth" | "twr" | "income";

export interface Performance {
  version: string;
  baseCurrency: string;
  start: string;
  end: string;
  gain: string | null;
  twr: string | null;
  mwr: string | null;
  income: string | null;
  realized: string | null;
  openingValue: string | null;
  closingValue: string | null;
  netWorthClose: string | null;
  netFlows: string | null;
  benchmarkReturn: string | null;
  notes: string[];
  series: { day: string; netWorth: string | null; twr: string | null }[];
  monthlyIncome: { month: string; value: string | null }[];
}

function scopeParams(version: string, scope: PortfolioScope) {
  const params = new URLSearchParams({ version });
  scope.ids.forEach((value) => params.append("accountId", value));
  return params;
}

export const dashboardApi = {
  overview: (version: string, scope: PortfolioScope) =>
    request<Overview>(`/dashboard/overview?${scopeParams(version, scope)}`),
  performance(version: string, scope: PortfolioScope, start: string, end: string) {
    const params = scopeParams(version, scope);
    params.set("start", start);
    params.set("end", end);
    if (scope.benchmark) params.set("benchmark", scope.benchmark);
    return request<Performance>(`/dashboard/performance?${params}`);
  },
  views: () => request<SavedView[]>("/dashboard/views"),
  saveView: (id: string, view: Omit<SavedView, "id">) =>
    request<SavedView>(`/dashboard/views/${id}`, "PUT", view),
  deleteView: (id: string) => request<void>(`/dashboard/views/${id}`, "DELETE"),
};
