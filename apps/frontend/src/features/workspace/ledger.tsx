import { Link, useSearchParams } from "react-router-dom";
import { useIsMobileViewport } from "@/hooks/use-platform";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import {
  entryTypes,
  filters,
  instrumentKinds,
  ledgerApi,
  type Activity,
  type ActivityFacts,
} from "@/api/ledger";
import { type Account, WorkspaceError } from "@/api/workspace";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useMemo, useRef, useState, type FormEvent } from "react";
import { Dialog, DialogContent, DialogTitle } from "@wealthfolio/ui/components/ui/dialog";
import { useAmountFormatting, useDateFormatting } from "@wealthfolio/ui";
import { CurrencySelect, Field, RequestError } from "./form-fields";
import { formText } from "./form-text";
import { useLedgerAccounts } from "./ledger-accounts";
import { usePortfolioSnapshot } from "./portfolio-snapshot";

const numericFields = {
  quantity: "Quantity",
  unitPrice: "Unit price",
  amount: "Amount",
  fee: "Fee",
  tax: "Tax",
  fxRate: "FX rate",
};

function AssetEditor() {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: ledgerApi.addAsset,
    onSuccess: () => client.invalidateQueries({ queryKey: ["ledger-assets"] }),
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save.mutate({
      symbol: formText(data, "symbol").toUpperCase(),
      kind: formText(data, "kind"),
      currency: formText(data, "currency"),
      venue: formText(data, "venue").toUpperCase() || null,
      contractMultiplier: formText(data, "multiplier") || null,
    });
  };
  return (
    <details className="workspace-panel">
      <summary className="cursor-pointer font-semibold">Add local instrument</summary>
      <form className="mt-4 grid gap-4 sm:grid-cols-2" onSubmit={submit}>
        <Field id="asset-symbol" label="Symbol">
          <Input id="asset-symbol" name="symbol" required maxLength={40} />
        </Field>
        <Field id="asset-kind" label="Instrument type">
          <select id="asset-kind" name="kind" className="workspace-field">
            {instrumentKinds.map((kind) => (
              <option key={kind}>{kind}</option>
            ))}
          </select>
        </Field>
        <Field id="asset-currency" label="Instrument currency">
          <CurrencySelect id="asset-currency" name="currency" required />
        </Field>
        <Field id="asset-venue" label="Venue code">
          <Input id="asset-venue" name="venue" maxLength={12} />
        </Field>
        <Field id="asset-multiplier" label="Contract multiplier">
          <Input id="asset-multiplier" name="multiplier" inputMode="decimal" />
        </Field>
        <div className="grid gap-2 sm:col-span-2">
          <RequestError error={save.error} />
          {save.isSuccess && (
            <p role="status">{save.data.symbol} is available in the local catalog.</p>
          )}
          <Button type="submit" className="justify-self-start" disabled={save.isPending}>
            Save instrument
          </Button>
        </div>
      </form>
    </details>
  );
}

function ActivityEditor({
  account,
  row,
  done,
  saved,
}: {
  account: Account;
  row?: Activity;
  done: () => void;
  saved: () => void;
}) {
  const [operationId] = useState(() => crypto.randomUUID());
  const [type, setType] = useState(row?.activityType ?? "BUY");
  const [symbol, setSymbol] = useState("");
  const [retry, setRetry] = useState<ActivityFacts>();
  const assets = useQuery({
    queryKey: ["ledger-assets", symbol],
    queryFn: () => ledgerApi.assets(symbol),
  });
  const save = useMutation({
    mutationFn: async (facts: ActivityFacts) => {
      if (row) await ledgerApi.edit(row.id, facts, row.version);
      else await ledgerApi.add(facts, operationId);
    },
    onSuccess: saved,
    onError: (error, facts) => {
      if (!row && error instanceof WorkspaceError && error.uncertain) setRetry(facts);
    },
  });
  const fields = save.error instanceof WorkspaceError ? save.error.fields : {};
  const security = ["BUY", "SELL", "DIVIDEND"].includes(type);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (retry) {
      save.mutate(retry);
      return;
    }
    const values = new FormData(event.currentTarget);
    const value = (key: string) => formText(values, key) || null;
    save.mutate({
      accountId: account.id,
      activityType: type,
      activityDate: value("activityDate") ?? "",
      settlementDate: value("settlementDate"),
      currency: value("currency") ?? "",
      assetId: value("assetId"),
      quantity: value("quantity"),
      unitPrice: value("unitPrice"),
      amount: value("amount"),
      fee: value("fee"),
      tax: value("tax"),
      fxRate: value("fxRate"),
      notes: value("notes"),
      subtype: values.has("subtype")
        ? value("subtype")
        : type === row?.activityType && row.subtype !== "SPENDING"
          ? row.subtype
          : null,
    });
  };
  const existingAsset = row?.assetId && !assets.data?.some((asset) => asset.id === row.assetId);
  return (
    <section className="workspace-panel" aria-label={row ? "Edit activity" : "New activity"}>
      <h2 className="text-lg font-semibold">{row ? "Edit activity" : "New activity"}</h2>
      <form onSubmit={submit} className="mt-4 grid gap-4">
        <fieldset
          disabled={save.isPending || Boolean(retry)}
          className="grid gap-4 sm:grid-cols-2 md:grid-cols-3"
        >
          <Field id="entry-type" label="Activity type" error={fields.activityType}>
            <select
              id="entry-type"
              className="workspace-field"
              value={type}
              onChange={(event) => setType(event.target.value)}
            >
              {entryTypes.map((entryType) => (
                <option key={entryType}>{entryType}</option>
              ))}
            </select>
          </Field>
          <Field id="entry-date" label="Activity date" error={fields.activityDate}>
            <Input
              id="entry-date"
              type="date"
              name="activityDate"
              required
              defaultValue={row?.activityDate}
            />
          </Field>
          <Field id="entry-settlement" label="Settlement date" error={fields.settlementDate}>
            <Input
              id="entry-settlement"
              type="date"
              name="settlementDate"
              defaultValue={row?.settlementDate ?? ""}
            />
          </Field>
          <Field id="entry-currency" label="Activity currency" error={fields.currency}>
            <CurrencySelect
              id="entry-currency"
              name="currency"
              required
              defaultValue={row?.currency ?? account.currency}
            />
          </Field>
          {(type === "BUY" || type === "SELL") && (
            <Field id="trade-intent" label="Trade intent">
              <select
                id="trade-intent"
                className="workspace-field"
                name="subtype"
                defaultValue={row?.subtype ?? ""}
              >
                <option value="">Automatic</option>
                <option value="POSITION_OPEN">Open position</option>
                <option value="POSITION_CLOSE">Close position</option>
              </select>
            </Field>
          )}
          {(account.accountType === "CASH" || account.accountType === "CREDIT_CARD") &&
            (["WITHDRAWAL", "FEE", "TAX"].includes(type) ||
              (type === "INTEREST" && account.accountType === "CREDIT_CARD")) && (
              <label className="flex items-center gap-2 self-center text-sm">
                <input
                  type="checkbox"
                  name="subtype"
                  value="SPENDING"
                  defaultChecked={row?.subtype === "SPENDING"}
                />
                Include in spending
              </label>
            )}
          {security && (
            <>
              <Field id="asset-lookup" label="Find instrument by symbol">
                <Input
                  id="asset-lookup"
                  placeholder="Search exact symbol"
                  maxLength={40}
                  onBlur={(event) => setSymbol(event.target.value.trim().toUpperCase())}
                />
              </Field>
              <Field id="entry-asset" label="Instrument" error={fields.assetId}>
                <select
                  id="entry-asset"
                  name="assetId"
                  className="workspace-field"
                  required
                  defaultValue={row?.assetId ?? ""}
                >
                  <option value="">Choose a local instrument</option>
                  {existingAsset && (
                    <option value={row.assetId ?? ""}>{row.assetSymbol ?? row.assetId}</option>
                  )}
                  {assets.data?.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.symbol} · {asset.venue ?? asset.kind} · {asset.currency}
                    </option>
                  ))}
                </select>
              </Field>
            </>
          )}
          {(Object.keys(numericFields) as (keyof typeof numericFields)[])
            .filter((name) => security || (name !== "quantity" && name !== "unitPrice"))
            .map((name) => (
              <Field
                key={name}
                id={`entry-${name}`}
                label={numericFields[name]}
                error={fields[name]}
              >
                <Input
                  id={`entry-${name}`}
                  name={name}
                  inputMode="decimal"
                  maxLength={66}
                  defaultValue={row?.[name] ?? ""}
                />
              </Field>
            ))}
          <Field id="entry-notes" label="Notes" error={fields.notes}>
            <Input id="entry-notes" name="notes" maxLength={400} defaultValue={row?.notes ?? ""} />
          </Field>
        </fieldset>
        <RequestError error={assets.error || save.error} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={save.isPending}>
            {retry ? "Retry save" : "Save activity"}
          </Button>
          <Button type="button" variant="outline" onClick={done} disabled={save.isPending}>
            Close
          </Button>
        </div>
      </form>
    </section>
  );
}

function AccountLedger({ account }: { account: Account }) {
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
    void queryClient.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
    void queryClient.invalidateQueries({ queryKey: ["portfolio", "status"] });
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

export function Ledger({
  accountId = "",
  initialArchived = false,
}: {
  accountId?: string;
  initialArchived?: boolean;
}) {
  const [archived, setArchived] = useState(initialArchived);
  const [params, setParams] = useSearchParams();
  const selected = accountId || params.get("account") || "";
  const setSelected = (id: string) => setParams((current) => {
    if (id) current.set("account", id); else current.delete("account");
    return current;
  });
  const accounts = useLedgerAccounts(archived);
  const { snapshot } = usePortfolioSnapshot();
  const { isBalanceHidden } = useBalancePrivacy();
  const amounts = useAmountFormatting();
  const dates = useDateFormatting();
  const choices = accounts.data?.pages.flatMap((page) => page.items) ?? [];
  const account =
    choices.find((item) => item.id === selected) ?? (selected ? undefined : choices[0]);
  const fixed = Boolean(accountId);
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="workspace-title">
          {fixed ? (account?.name ?? "Account activities") : "Activities"}
        </h1>
        <PrivacyToggle />
      </header>
      {fixed && account && (
        <div className="workspace-panel flex flex-wrap items-center gap-4">
          <span>
            {account.currency}
            {archived ? " · Archived" : " · Active"}
          </span>
          {snapshot.data?.accounts.find((item) => item.accountId === account.id) && snapshot.data.baseCurrency && (
            <span>
              Published value ({snapshot.data.baseCurrency === account.currency ? "native" : `converted to ${snapshot.data.baseCurrency}`}){" "}
              {isBalanceHidden ? "Hidden" : (() => {
                const value = snapshot.data.accounts.find((item) => item.accountId === account.id)?.summary.netWorth;
                return value == null ? "Unavailable" : amounts.formatAmount(value, snapshot.data.baseCurrency!);
              })()}{snapshot.data.asOf ? ` · ${dates.formatCalendarDate(snapshot.data.asOf)}` : ""}
            </span>
          )}
          {!archived && (
            <Link className="underline" to={`/holdings?account=${account.id}`}>
              View account holdings
            </Link>
          )}
          <Link className="underline" to="/activities">
            All activities
          </Link>
          <Link className="underline" to="/settings/accounts">Back to accounts</Link>
        </div>
      )}
      {!fixed && (
        <div className="workspace-panel grid gap-4 sm:grid-cols-2">
          <Field id="account-scope" label="Account status">
            <select
              id="account-scope"
              className="workspace-field"
              value={String(archived)}
              onChange={(event) => {
                setArchived(event.target.value === "true");
                setSelected("");
              }}
            >
              <option value="false">Active accounts</option>
              <option value="true">Archived accounts</option>
            </select>
          </Field>
          <Field id="ledger-account" label="Account">
            <select
              id="ledger-account"
              className="workspace-field"
              value={account?.id ?? ""}
              onChange={(event) => setSelected(event.target.value)}
            >
              {selected && !account && <option value="">Selected account unavailable or not yet loaded</option>}
              {!choices.length && <option value="">No accounts available</option>}
              {choices.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <RequestError error={accounts.error} />
          {accounts.hasNextPage && (
            <Button variant="outline" onClick={() => void accounts.fetchNextPage()}>
              Load more accounts
            </Button>
          )}
        </div>
      )}
      {selected && !account && accounts.isPending && <p role="status">Loading account…</p>}
      {fixed && !account && accounts.hasNextPage && (
        <Button onClick={() => void accounts.fetchNextPage()}>Load account</Button>
      )}
      {selected && !account && accounts.isSuccess && !accounts.hasNextPage && (
        <p>Account unavailable.</p>
      )}
      {account && <AccountLedger key={account.id} account={account} />}
      {!archived && <AssetEditor />}
    </div>
  );
}
