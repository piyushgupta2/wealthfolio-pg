import { request } from "./workspace";

export const balanceKinds = {
  PROPERTY: "Property",
  VEHICLE: "Vehicle",
  COLLECTIBLE: "Collectible",
  METALS: "Precious metals",
  OTHER: "Other asset",
  LOAN: "Loan",
} as const;

export interface Valuation {
  day: string;
  value: string;
}

export interface NewBalanceItem {
  id: string;
  name: string;
  currency: string;
  kind: keyof typeof balanceKinds;
  linkedAssetId: string | null;
  initial: Valuation;
}

export interface BalanceItem extends NewBalanceItem {
  version: number;
  valuations: Valuation[];
}

export interface HealthIssue {
  code: string;
  subject: string;
  repairPath: string;
}

export const balanceApi = {
  items: () => request<BalanceItem[]>("/balance-sheet"),
  create: (data: NewBalanceItem) => request<BalanceItem>("/balance-sheet", "POST", data),
  value: (id: string, data: Valuation & { version: number }) =>
    request<BalanceItem>(`/balance-sheet/${id}/valuation`, "PUT", data),
  health: () =>
    request<{ issues: HealthIssue[]; publicationChecksPending: boolean }>("/health/report"),
};
