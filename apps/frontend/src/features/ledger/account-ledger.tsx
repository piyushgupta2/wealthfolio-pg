import { portfolioKeys } from "@/features/portfolio/queries";
import { Link } from "react-router-dom";
import { useIsMobileViewport } from "@/hooks/use-platform";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { filters, ledgerApi, type Activity } from "@/api/ledger";
import { type Account } from "@/api/workspace";
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useMemo, useRef, useState } from "react";
import { Dialog, DialogContent, DialogTitle } from "@wealthfolio/ui/components/ui/dialog";
import { useAmountFormatting, useDateFormatting } from "@wealthfolio/ui";
import { Field, RequestError } from "@/features/workspace/form-fields";

import { ActivityEditor } from "./activity-editor";

export function AccountLedger({ account }: { account: Account }) {
  const mobile = useIsMobileViewport();
  const { isBalanceHidden } = useBalancePrivacy();
  const dates = useDateFormatting();
  const amounts = useAmountFormatting();
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [type, setType] = useState("");
  const [editor, setEditor] = useState<Activity | "new" | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const returnFocus = useRef<HTMLButtonElement | null>(null);
  const queryClient = useQueryClient();
  const rows = useInfiniteQuery({
    queryKey: ["ledger", account.id, start, end, type],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => ledgerApi.list(account.id, start, end, type, pageParam),
    getNextPageParam: (page) => page.nextCursor,
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["ledger", account.id] });
    void queryClient.invalidateQueries({ queryKey: portfolioKeys.snapshot });
    void queryClient.invalidateQueries({ queryKey: portfolioKeys.status });
  };
  const remove = useMutation({
    mutationFn: ledgerApi.remove,
    onSuccess: () => {
      setSelectedId(null);
      setMessage("Activity deleted. Rebuild the portfolio to update derived valuations.");
      refresh();
    },
  });
  const items = useMemo(() => rows.data?.pages.flatMap((page) => page.items) ?? [], [rows.data]);
  const selected = items.find((item) => item.id === selectedId);
  const groups = useMemo(() => {
    const result = new Map<string, Activity[]>();
    for (const item of items) result.set(item.activityDate, [...(result.get(item.activityDate) ?? []), item]);
    return [...result];
  }, [items]);
  const closeDetails = () => {
    setSelectedId(null);
    requestAnimationFrame(() => returnFocus.current?.focus());
  };
  const detail = selected && (
    <div className="grid gap-4" aria-label="Activity details">
      <div>
        <p className="text-muted-foreground text-sm">{dates.formatCalendarDate(selected.activityDate)} · {account.name}</p>
        <h2 className="text-lg font-semibold">{selected.activityType.replaceAll("_", " ")}{selected.assetSymbol && ` · ${selected.assetSymbol}`}</h2>
        <p className="text-muted-foreground text-sm">{selected.status}{selected.needsReview ? " · Needs review" : ""}</p>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        {([['Amount', selected.amount], ['Quantity', selected.quantity], ['Native price', selected.unitPrice], ['Fee', selected.fee], ['Tax', selected.tax]] as const).map(([label, value]) => (
          <div key={label}><dt className="text-muted-foreground">{label}</dt><dd>{value == null ? "Unavailable" : isBalanceHidden ? "Hidden" : label === "Quantity" ? value : amounts.formatAmount(value, selected.currency)}</dd></div>
        ))}
      </dl>
      {selected.notes && !isBalanceHidden && <p className="text-sm">{selected.notes}</p>}
      {selected.editable && !account.isArchived && !isBalanceHidden ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={Boolean(editor) || remove.isPending} onClick={() => { setEditor(selected); if (mobile) closeDetails(); }}>Edit</Button>
          <Button size="sm" variant="outline" disabled={Boolean(editor) || remove.isPending} onClick={() => { if (window.confirm("Delete this activity?")) remove.mutate(selected.id); }}>Delete</Button>
        </div>
      ) : <p className="text-muted-foreground text-sm">{isBalanceHidden ? "Actions hidden in privacy mode." : "Read only"}</p>}
      <RequestError error={remove.error} />
      {!mobile && <Button className="w-fit" variant="ghost" onClick={closeDetails}>Close details</Button>}
    </div>
  );
  return (
    <>
      <details className="workspace-panel" open>
        <summary className="cursor-pointer font-semibold">Filters</summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          <Field id="filter-start" label="From"><Input id="filter-start" type="date" value={start} onChange={(event) => { setStart(event.target.value); setSelectedId(null); }} /></Field>
          <Field id="filter-end" label="To"><Input id="filter-end" type="date" value={end} onChange={(event) => { setEnd(event.target.value); setSelectedId(null); }} /></Field>
          <Field id="filter-type" label="Filter by type"><select id="filter-type" className="workspace-field" value={type} onChange={(event) => { setType(event.target.value); setSelectedId(null); }}><option value="">All types</option>{filters.map((filter) => <option key={filter}>{filter}</option>)}</select></Field>
        </div>
      </details>
      <div className="flex flex-wrap gap-3">
        {!account.isArchived && !isBalanceHidden && <Button onClick={() => setEditor("new")} disabled={Boolean(editor)}>Add activity</Button>}
        {!account.isArchived && <Link className="self-center underline" to={`/import?account=${encodeURIComponent(account.id)}`}>Import into this account</Link>}
      </div>
      {message && <p role="status" className="text-sm">{message}</p>}
      {editor && !isBalanceHidden && <ActivityEditor key={editor === "new" ? "new" : editor.id} account={account} row={editor === "new" ? undefined : editor} done={() => setEditor(null)} saved={() => { setEditor(null); setMessage("Activity saved. Rebuild the portfolio to update derived valuations."); refresh(); }} />}
      <div className="grid min-w-0 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(18rem,0.7fr)]">
        <section className="workspace-panel min-w-0" aria-label="Activity list">
          <RequestError error={rows.error} />
          {rows.isError && <Button variant="outline" onClick={() => void rows.refetch()}>Retry loading activities</Button>}
          {rows.isPending && <p role="status">Loading activities…</p>}
          {rows.isSuccess && !items.length && <p>No matching activities.</p>}
          {groups.map(([day, dayRows]) => <section key={day} aria-label={dates.formatCalendarDate(day)}>
            <h2 className="text-muted-foreground border-border border-b py-2 text-sm font-medium">{dates.formatCalendarDate(day)}</h2>
            <ul className="divide-border divide-y">{dayRows.map((row) => <li key={row.id}>
              <button type="button" aria-pressed={row.id === selectedId} className="hover:bg-muted/40 focus-visible:outline-ring flex w-full min-w-0 items-center justify-between gap-3 rounded px-2 py-3 text-start focus-visible:outline-2" onClick={(event) => { returnFocus.current = event.currentTarget; setSelectedId(row.id); }}>
                <span className="min-w-0"><span className="block truncate font-medium">{row.activityType.replaceAll("_", " ")}{row.assetSymbol && ` · ${row.assetSymbol}`}</span><span className="text-muted-foreground block text-xs">{row.status}{row.needsReview ? " · Needs review" : ""}</span></span>
                <span className="shrink-0 text-end text-sm tabular-nums">{isBalanceHidden ? "Hidden" : row.amount != null ? amounts.formatAmount(row.amount, row.currency) : row.quantity != null && row.unitPrice != null ? `${row.quantity} × ${amounts.formatAmount(row.unitPrice, row.currency)}` : "Unavailable"}</span>
              </button>
            </li>)}</ul>
          </section>)}
          {rows.hasNextPage && <Button className="mt-3" variant="outline" disabled={rows.isFetchingNextPage} onClick={() => void rows.fetchNextPage()}>Load more activities</Button>}
        </section>
        {!mobile && <aside className="workspace-panel min-w-0 self-start" aria-label="Selected activity">{detail ?? <p className="text-muted-foreground text-sm">Select an activity to view details.</p>}</aside>}
      </div>
      {mobile && <Dialog open={Boolean(selected)} onOpenChange={(open) => { if (!open) closeDetails(); }}><DialogContent><DialogTitle>Activity details</DialogTitle>{detail}</DialogContent></Dialog>}
    </>
  );
}
