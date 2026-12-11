import { request } from "./workspace";

export const assetClasses = {
  Cash: "Cash",
  EQUITY: "Equities",
  ETF: "ETFs",
  MUTUAL_FUND: "Mutual funds",
  BOND: "Bonds",
  CRYPTO: "Crypto",
  OPTION: "Options",
  OTHER: "Other instruments",
  Other: "Unclassified",
  "In transit": "In transit",
} as const;

type Class = keyof typeof assetClasses;
export type Weights = Partial<Record<Class, string>>;

export interface Goal {
  name: string;
  accountId: string;
  target: string;
  currency: string;
  annualLimit: string | null;
  limitCurrency: string;
}

export interface Budget {
  accounts: string[];
  budget: string | null;
  currency: string;
}

interface PlanningSettings {
  targets: { weights: Weights };
  goal: Goal | null;
  spending: Budget | null;
}

interface Worksheet {
  currency: string;
  total: string | null;
  rows: {
    kind: string;
    actual: string;
    weight: string;
    targetWeight: string;
    adjustment: string;
  }[];
}

interface GoalProgress {
  asOf: string | null;
  value: string | null;
  contributed: string | null;
  remaining: string | null;
  year: number;
  missing: number;
}

interface SpendingReport {
  month: string;
  currency: string;
  knownSpending: string;
  budget: string | null;
  remaining: string | null;
  entries: number;
  missing: number;
}

export const classLabel = (kind: string) => assetClasses[kind as Class] ?? kind;

export const planningApi = {
  settings: () => request<PlanningSettings>("/planning/settings"),
  worksheet: (version: string) => request<Worksheet>(`/planning/rebalance?version=${version}`),
  saveTargets: (weights: Weights) =>
    request<{ weights: Weights }>("/planning/targets", "PUT", { weights }),
  saveGoal: (data: Goal) => request<Goal>("/planning/goal", "PUT", data),
  removeGoal: () => request<void>("/planning/goal", "DELETE"),
  progress: (year: string) => request<GoalProgress>(`/planning/goal?year=${year}`),
  saveBudget: (data: Budget) => request<Budget>("/planning/spending", "PUT", data),
  spending: (month: string) => request<SpendingReport>(`/planning/spending?month=${month}`),
};
