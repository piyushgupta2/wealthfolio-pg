import { request } from "./workspace";

export type CostBasisMethod = "FIFO" | "LIFO" | "HIFO" | "WAC";
export type Section = "holdings" | "lots" | "disposals";

export interface DailyValue {
  day: string;
  netWorth: string | null;
  contribution: string | null;
  internalContribution: string | null;
  realized: string | null;
  income: string | null;
  status: string[];
}

export interface PortfolioSnapshot {
  version: string | null;
  baseCurrency: string | null;
  pending: boolean;
  start: string | null;
  asOf: string | null;
  publishedAt: string | null;
  balanceStatement: {
    assets: Record<string, string>;
    liabilities: Record<string, string>;
    assetTotal: string;
    liabilityTotal: string;
    netWorth: string;
  } | null;
  accounts: {
    accountId: string;
    accountType: string | null;
    name: string;
    archived: boolean;
    cash: Record<string, string>;
    summary: DailyValue;
  }[];
}

export interface PortfolioPosition {
  assetId: string;
  symbol: string;
  name: string | null;
  logoUrl: string | null;
  venue: string | null;
  kind: string;
  currency: string | null;
  quantity: string;
  unitPrice: string | null;
  priceDay: string | null;
  baseUnitPrice: string | null;
  marketValue: string | null;
  unrealizedGain: string | null;
  unrealizedReturn: string | null;
  accounts: { id: string; name: string }[];
}

interface PortfolioPositions {
  version: string;
  asOf: string;
  baseCurrency: string;
  items: PortfolioPosition[];
}

interface Position {
  assetId: string;
  symbol?: string;
  activityId?: string;
  quantity: string;
  currency: string | null;
  basis: string | null;
  basisCurrency?: string | null;
  marketValue?: string | null;
  gain?: string | null;
  day?: string;
  acquired?: string;
}

export interface Observation {
  positions: { assetId: string; quantity: string; basis: string | null; currency: string }[];
  cash: Record<string, string>;
  contributions: Record<string, string>;
}

export const portfolioApi = {
  positions: (version: string, accountId?: string) =>
    request<PortfolioPositions>(`/dashboard/holdings?${new URLSearchParams({ version, ...(accountId ? { accountId } : {}) })}`),
  snapshot: (version?: string) =>
    request<PortfolioSnapshot>(
      `/portfolio/snapshot${version ? `?version=${encodeURIComponent(version)}` : ""}`,
    ),
  status: () => request<{ state: string; updatedAt: string | null }>("/portfolio/status"),
  rebuild: () => request<{ statusUrl: string }>("/portfolio/rebuild", "POST", {}),
  history: (account: string, version: string, start: string, end: string) =>
    request<DailyValue[]>(
      `/portfolio/accounts/${account}/history?${new URLSearchParams({ version, start, end })}`,
    ),
  page: (account: string, version: string, section: Section, page: number) =>
    request<{ items: Position[]; nextPage: number | null }>(
      `/portfolio/accounts/${account}/${section}?${new URLSearchParams({ version, page: String(page) })}`,
    ),
  getPolicy: (account: string) =>
    request<{ costBasisMethod: CostBasisMethod }>(`/portfolio/accounts/${account}/policy`),
  policy: (account: string, costBasisMethod: CostBasisMethod) =>
    request<void>(`/portfolio/accounts/${account}/policy`, "PUT", { costBasisMethod }),
  getObservation: (account: string, day: string) =>
    request<Observation & { version: string }>(
      `/portfolio/accounts/${account}/observations/${day}`,
    ),
  saveObservation: (
    account: string,
    day: string,
    data: Observation,
    version: string,
    confirmEmpty: boolean,
  ) =>
    request<void>(
      `/portfolio/accounts/${account}/observations/${day}?${new URLSearchParams({
        expectedVersion: version,
        confirmEmpty: String(confirmEmpty),
      })}`,
      "PUT",
      data,
    ),
  deleteObservation: (account: string, day: string, version: string) =>
    request<void>(
      `/portfolio/accounts/${account}/observations/${day}?${new URLSearchParams({
        expectedVersion: version,
      })}`,
      "DELETE",
    ),
};

export const eventActions = {
  CASH_TRANSFER: "Cash transfer",
  SECURITY_TRANSFER: "Security transfer",
  FX_CONVERSION: "Currency conversion",
  SECURITY_CONVERSION: "Security conversion",
  SPLIT: "Stock split",
  OPTION_EXPIRY: "Option expiry",
  RETURN_OF_CAPITAL: "Return of capital",
  NOTIONAL_DISTRIBUTION: "Notional distribution",
} as const;
export type EventAction = keyof typeof eventActions;

export interface PortfolioEvent {
  operationId: string;
  action: EventAction;
  accountId: string;
  targetAccountId: string | null;
  day: string;
  currency: string;
  targetCurrency: string | null;
  assetId: string | null;
  targetAssetId: string | null;
  amount: string;
  targetAmount: string | null;
}

export const portfolioEventApi = {
  add: (body: PortfolioEvent) =>
    request<{ committed: number; skipped: number; ids: string[] }>(
      "/portfolio/events",
      "POST",
      body,
    ),
  remove: (id: string) => request<void>(`/portfolio/events/${id}?confirmed=true`, "DELETE"),
};
