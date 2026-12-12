import { portfolioApi } from "@/api/portfolio";
import { WorkspaceError } from "@/api/workspace";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { portfolioKeys, portfolioQueries } from "./queries";

export const running = (state?: string) => state === "running" || state === "queued";

export function usePortfolioSnapshot() {
  const client = useQueryClient();
  const status = useQuery({
    queryKey: portfolioKeys.status,
    queryFn: portfolioApi.status,
    refetchInterval: (query) => (running(query.state.data?.state) ? 2000 : 60_000),
  });
  const updates = status.data?.state === "complete" ? status.data.updatedAt : null;
  useEffect(() => {
    if (updates) void client.invalidateQueries({ queryKey: portfolioKeys.snapshot });
  }, [client, updates]);
  const snapshot = useQuery(portfolioQueries.snapshot);
  return { snapshot, status };
}

export function usePortfolioRebuild() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: portfolioApi.rebuild,
    onSuccess: () => client.invalidateQueries({ queryKey: portfolioKeys.status }),
  });
}

export function useRecoverPublication(error: unknown, message = "version is no longer") {
  const client = useQueryClient();
  useEffect(() => {
    if (error instanceof WorkspaceError && error.status === 404 && error.message.includes(message)) {
      void client.invalidateQueries({ queryKey: portfolioKeys.snapshot });
    }
  }, [client, error, message]);
}
