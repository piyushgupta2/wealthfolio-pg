import { workspaceApi } from "@/api/workspace";
import { useInfiniteQuery } from "@tanstack/react-query";

export function useLedgerAccounts(archived: boolean) {
  return useInfiniteQuery({
    queryKey: ["accounts", "ledger", archived],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => workspaceApi.listAccounts(archived, pageParam),
    getNextPageParam: (page) => page.nextCursor,
  });
}
