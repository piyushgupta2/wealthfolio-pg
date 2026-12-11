import { Link } from "react-router-dom";
import { useIsMobileViewport } from "@/hooks/use-platform";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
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
import { useMemo, useState, type FormEvent } from "react";
import { ActivityType, ActivityStatus } from "@/lib/constants";
import type { ActivityDetails } from "@/lib/types";
import { ActivityTable } from "@/pages/activity/components/activity-table/activity-table";
import { CurrencySelect, Field, RequestError } from "./form-fields";
import { formText } from "./form-text";
import { useLedgerAccounts } from "./ledger-accounts";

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
}: {
  account: Account;
  row?: Activity;
  done: () => void;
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
    onSuccess: done,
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
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [type, setType] = useState("");
  const [editor, setEditor] = useState<Activity | "new" | null>(null);
  const queryClient = useQueryClient();
  const rows = useInfiniteQuery({
    queryKey: ["ledger", account.id, start, end, type],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => ledgerApi.list(account.id, start, end, type, pageParam),
    getNextPageParam: (page) => page.nextCursor,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["ledger", account.id] });
  const remove = useMutation({ mutationFn: ledgerApi.remove, onSuccess: refresh });
  const items = useMemo(() => rows.data?.pages.flatMap((page) => page.items) ?? [], [rows.data]);
  const activityById = useMemo(() => new Map(items.map((row) => [row.id, row])), [items]);
  const tableRows = useMemo<ActivityDetails[]>(
    () =>
      items.map((row) => {
        const date = new Date(row.occurredAt);
        return {
          id: row.id,
          activityType:
            Object.values(ActivityType).find((value) => value === row.activityType) ??
            ActivityType.UNKNOWN,
          status: Object.values(ActivityStatus).find((value) => value === row.status),
          subtype: row.subtype,
          date,
          activityDate: row.activityDate,
          createdAt: date,
          updatedAt: date,
          accountId: row.accountId,
          accountName: account.name,
          accountCurrency: account.currency,
          assetId: row.assetId ?? "",
          assetSymbol: row.assetSymbol ?? "",
          assetLogoUrl: row.assetLogoUrl,
          quantity: row.quantity,
          unitPrice: row.unitPrice,
          amount: row.amount,
          fee: row.fee,
          tax: row.tax,
          currency: row.currency,
          fxRate: row.fxRate,
          needsReview: row.needsReview,
          comment: row.notes ?? undefined,
        };
      }),
    [items, account.name, account.currency],
  );
  const edit = (activity?: ActivityDetails) => {
    const row = activity && activityById.get(activity.id);
    if (row?.editable && !isBalanceHidden && !editor && !remove.isPending) setEditor(row);
  };
  return (
    <>
      <div className="workspace-panel grid gap-4 sm:grid-cols-3">
        <Field id="filter-start" label="From">
          <Input
            id="filter-start"
            type="date"
            value={start}
            onChange={(event) => setStart(event.target.value)}
          />
        </Field>
        <Field id="filter-end" label="To">
          <Input
            id="filter-end"
            type="date"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
          />
        </Field>
        <Field id="filter-type" label="Filter by type">
          <select
            id="filter-type"
            className="workspace-field"
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            <option value="">All types</option>
            {filters.map((filter) => (
              <option key={filter}>{filter}</option>
            ))}
          </select>
        </Field>
      </div>
      {!account.isArchived && !isBalanceHidden && (
        <Button
          className="justify-self-start"
          onClick={() => setEditor("new")}
          disabled={Boolean(editor)}
        >
          Add activity
        </Button>
      )}
      {editor && !isBalanceHidden && (
        <ActivityEditor
          key={editor === "new" ? "new" : editor.id}
          account={account}
          row={editor === "new" ? undefined : editor}
          done={() => {
            setEditor(null);
            void refresh();
          }}
        />
      )}
      <section className="workspace-panel grid gap-3" aria-label="Activity list">
        <RequestError error={rows.error || remove.error} />
        {rows.isError && (
          <Button
            variant="outline"
            className="justify-self-start"
            onClick={() => void rows.refetch()}
          >
            Retry loading activities
          </Button>
        )}
        {!rows.isError && mobile && (
          <div className="grid gap-3">
            {rows.isPending && <p role="status">Loading activities…</p>}
            {rows.isSuccess && items.length === 0 && <p>No matching activities.</p>}
            <ul className="divide-border divide-y">
              {items.map((row) => (
                <li className="grid gap-1 py-3 text-sm" key={row.id}>
                  <span>{row.activityDate}</span>
                  <span className="font-medium">
                    {row.activityType}
                    {row.assetSymbol && ` · ${row.assetSymbol}`}
                  </span>
                  {row.amount && (
                    <span>{isBalanceHidden ? "Hidden" : `${row.amount} ${row.currency}`}</span>
                  )}
                  {row.editable && !isBalanceHidden && (
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={Boolean(editor) || remove.isPending}
                        onClick={() => setEditor(row)}
                      >
                        Edit
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={Boolean(editor) || remove.isPending}
                        onClick={() => {
                          if (window.confirm("Delete this activity?")) remove.mutate(row.id);
                        }}
                      >
                        Delete
                      </Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {rows.hasNextPage && (
              <Button
                variant="outline"
                disabled={rows.isFetchingNextPage}
                onClick={() => void rows.fetchNextPage()}
              >
                Load more activities
              </Button>
            )}
          </div>
        )}
        {!rows.isError && !mobile && (
          <ActivityTable
            activities={tableRows}
            isLoading={rows.isPending}
            sorting={[{ id: "date", desc: true }]}
            onSortingChange={() => undefined}
            allowSorting={false}
            groupByDay
            handleEdit={edit}
            renderRowActions={(activity) => {
              const row = activityById.get(activity.id);
              if (!row?.editable || isBalanceHidden)
                return <span className="text-muted-foreground text-xs">Read only</span>;
              return (
                <div className="flex justify-end gap-1">
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={Boolean(editor) || remove.isPending}
                    onClick={() => edit(activity)}
                  >
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={Boolean(editor) || remove.isPending}
                    onClick={() => {
                      if (window.confirm("Delete this activity?")) remove.mutate(row.id);
                    }}
                  >
                    Delete
                  </Button>
                </div>
              );
            }}
            hasNextPage={rows.hasNextPage}
            isFetching={rows.isFetching}
            isFetchingNextPage={rows.isFetchingNextPage}
            hasLoadMoreError={rows.isFetchNextPageError}
            onLoadMore={() => void rows.fetchNextPage()}
          />
        )}
      </section>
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
  const [selected, setSelected] = useState(accountId);
  const accounts = useLedgerAccounts(archived);
  const choices = accounts.data?.pages.flatMap((page) => page.items) ?? [];
  const account =
    choices.find((item) => item.id === selected) ?? (accountId ? undefined : choices[0]);
  const fixed = Boolean(accountId);
  return (
    <div className="grid gap-5">
      <h1 className="workspace-title">
        {fixed ? (account?.name ?? "Account activities") : "Activities"}
      </h1>
      {fixed && account && (
        <div className="flex flex-wrap items-center gap-4">
          <span>
            {account.currency}
            {archived ? " · Archived" : " · Active"}
          </span>
          {!archived && (
            <Link className="underline" to={`/import?account=${account.id}`}>
              Import into this account
            </Link>
          )}
          {!archived && (
            <Link className="underline" to={`/holdings?account=${account.id}`}>
              View account holdings
            </Link>
          )}
          <Link className="underline" to="/activities">
            All activities
          </Link>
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
      {fixed && !account && accounts.isPending && <p role="status">Loading account…</p>}
      {fixed && !account && accounts.hasNextPage && (
        <Button onClick={() => void accounts.fetchNextPage()}>Load account</Button>
      )}
      {fixed && !account && accounts.isSuccess && !accounts.hasNextPage && (
        <p>Account unavailable.</p>
      )}
      {account && <AccountLedger key={account.id} account={account} />}
      {!archived && <AssetEditor />}
    </div>
  );
}
