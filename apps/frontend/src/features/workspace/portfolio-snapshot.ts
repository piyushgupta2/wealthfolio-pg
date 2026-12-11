import { portfolioApi } from "@/api/portfolio";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

export const running = (state?: string) => state === "running" || state === "queued";

export function usePortfolioSnapshot() {
  const client = useQueryClient();
  const status = useQuery({
    queryKey: ["portfolio", "status"],
    queryFn: portfolioApi.status,
    refetchInterval: (query) => (running(query.state.data?.state) ? 2000 : 60_000),
  });
  const updates = status.data?.state === "complete" ? status.data.updatedAt : null;
  useEffect(() => {
    if (updates) void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
  }, [client, updates]);
  const snapshot = useQuery({
    queryKey: ["portfolio", "snapshot"],
    queryFn: () => portfolioApi.snapshot(),
    refetchInterval: 60_000,
  });
  return { snapshot, status };
}
