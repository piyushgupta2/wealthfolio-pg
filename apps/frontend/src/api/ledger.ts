import { request } from "./workspace";

export const entryTypes = [
  "BUY",
  "SELL",
  "DIVIDEND",
  "INTEREST",
  "DEPOSIT",
  "WITHDRAWAL",
  "FEE",
  "TAX",
  "CREDIT",
] as const;
export const filters = [
  ...entryTypes,
  "TRANSFER_IN",
  "TRANSFER_OUT",
  "SPLIT",
  "ADJUSTMENT",
  "UNKNOWN",
];
export const instrumentKinds = [
  "EQUITY",
  "ETF",
  "MUTUAL_FUND",
  "BOND",
  "CRYPTO",
  "OPTION",
  "OTHER",
] as const;

export interface Instrument {
  id: string;
  symbol: string;
  kind: string;
  currency: string;
  venue: string | null;
  contractMultiplier?: string | null;
}

export interface ActivityFacts {
  accountId: string;
  activityDate: string;
  settlementDate: string | null;
  activityType: string;
  assetId: string | null;
  currency: string;
  quantity: string | null;
  unitPrice: string | null;
  amount: string | null;
  fee: string | null;
  tax: string | null;
  fxRate: string | null;
  notes: string | null;
  subtype: string | null;
}

export interface Activity extends ActivityFacts {
  id: string;
  assetSymbol: string | null;
  assetLogoUrl: string | null;
  occurredAt: string;
  status: string;
  needsReview: boolean;
  version: number;
  editable: boolean;
}

interface LedgerPage {
  items: Activity[];
  nextCursor: string | null;
}
interface ImportPreview {
  digest: string;
  rows: { row: number; activity: Activity | null; error: string | null }[];
}
interface ImportReceipt {
  committed: number;
  skipped: number;
  ids: string[];
}

export const ledgerApi = {
  list(accountId: string, start: string, end: string, type: string, cursor: string | null) {
    const params = new URLSearchParams({ accountId });
    for (const [key, value] of Object.entries({ start, end, type, cursor })) {
      if (value) params.set(key, value);
    }
    return request<LedgerPage>(`/activities?${params}`);
  },
  add: (data: ActivityFacts, operationId: string) =>
    request<ImportReceipt>("/activities", "POST", { ...data, operationId }),
  edit: (id: string, data: ActivityFacts, version: number) =>
    request<Activity>(`/activities/${encodeURIComponent(id)}`, "PUT", { ...data, version }),
  remove: (id: string) =>
    request<void>(`/activities/${encodeURIComponent(id)}?confirmed=true`, "DELETE"),
  assets: (symbol: string) =>
    request<Instrument[]>(`/assets${symbol ? `?symbol=${encodeURIComponent(symbol)}` : ""}`),
  addAsset: (data: Omit<Instrument, "id">) => request<Instrument>("/assets", "POST", data),
  preview: (accountId: string, content: string) =>
    request<ImportPreview>("/activities/import/preview", "POST", { accountId, content }),
  confirm: (accountId: string, content: string, digest: string) =>
    request<ImportReceipt>("/activities/import", "POST", { accountId, content, digest }),
};

export function activityEconomics(row: Activity) {
  const value =
    row.amount ?? [row.quantity, row.unitPrice].filter((part) => part !== null).join(" × ");
  return value ? `${value} ${row.currency}` : row.currency;
}
