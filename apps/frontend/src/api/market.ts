import { request } from "./workspace";

interface Point {
  day: string;
  value: string;
  source: string;
  observedAt: string;
  fetchedAt: string | null;
}

interface MarketStatus {
  state: string;
  updatedAt: string | null;
  completed: number;
  failed: number;
  sources: Record<string, number>;
}

interface LatestMarkets {
  points: Record<string, Point>;
  publishedVersion: string | null;
  pending: boolean;
  pollAfterSeconds: number;
}

export const marketApi = {
  latest: () => request<LatestMarkets>("/market-data/latest"),
  status: () => request<MarketStatus>("/market-data/status"),
  refresh: () => request<{ statusUrl: string }>("/market-data/sync", "POST", {}),
  history: (key: string, start: string, end: string) =>
    request<Point[]>(`/market-data/history?${new URLSearchParams({ key, start, end })}`),
  override: (key: string, day: string, value: string) =>
    request<void>("/market-data/override", "PUT", { key, day, value }),
  removeOverride: (key: string, day: string) =>
    request<void>(`/market-data/override?${new URLSearchParams({ key, day })}`, "DELETE"),
};
