import { entryTypes, ledgerApi, type Activity, type ActivityFacts } from "@/api/ledger";
import { type Account, WorkspaceError } from "@/api/workspace";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useState, type FormEvent } from "react";
import { CurrencySelect, Field, RequestError } from "@/features/workspace/form-fields";
import { formText } from "@/features/workspace/form-text";


const numericFields = {
  quantity: "Quantity",
  unitPrice: "Unit price",
  amount: "Amount",
  fee: "Fee",
  tax: "Tax",
  fxRate: "FX rate",
};

export function ActivityEditor({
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
