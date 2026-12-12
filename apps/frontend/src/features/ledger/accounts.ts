import { workspaceApi, WorkspaceError, type Account } from "@/api/workspace";
import { skipToken, useInfiniteQuery, useQuery } from "@tanstack/react-query";

export function useLedgerAccount(id: string) {
  return useQuery({
    queryKey: ["accounts", "detail", id],
    queryFn: id ? () => workspaceApi.getAccount(id) : skipToken,
  });
}

export function useLedgerAccounts(archived: boolean) {
  return useInfiniteQuery({
    queryKey: ["accounts", "ledger", archived],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => workspaceApi.listAccounts(archived, pageParam),
    getNextPageParam: (page) => page.nextCursor,
  });
}

export function isAccountUnavailable(error: unknown) {
  return error instanceof WorkspaceError && (error.status === 404 || error.status === 422);
}

export function includeSelectedAccount(choices: Account[], selected?: Account) {
  return selected && !choices.some((choice) => choice.id === selected.id)
    ? [selected, ...choices]
    : choices;
}
