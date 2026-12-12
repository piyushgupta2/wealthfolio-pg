import type { paths } from "./generated/dashboard-overview";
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

type OverviewOperation = paths["/api/v1/dashboard/overview"]["get"];
type OverviewQuery = OverviewOperation["parameters"]["query"];
export type Overview = OverviewOperation["responses"][200]["content"]["application/json"];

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
  overview: (version: OverviewQuery["version"], scope: PortfolioScope, currency?: NonNullable<OverviewQuery["currency"]>) => {
    const query: OverviewQuery = { version, accountId: scope.ids, currency };
    const params = new URLSearchParams({ version: query.version });
    query.accountId?.forEach((id) => params.append("accountId", id));
    if (query.currency) params.set("currency", query.currency);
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
