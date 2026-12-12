import { ledgerApi } from "@/api/ledger";
import {
  eventActions,
  portfolioEventApi,
  type EventAction,
  type PortfolioEvent,
} from "@/api/portfolio";
import { WorkspaceError, type Account } from "@/api/workspace";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useState, type FormEvent } from "react";
import { CurrencySelect, Field, RequestError } from "@/features/workspace/form-fields";

export function PortfolioEvents({ account, accounts }: { account: Account; accounts: Account[] }) {
  const [action, setAction] = useState<EventAction>("CASH_TRANSFER");
  const [operationId, setOperationId] = useState(() => crypto.randomUUID());
  const [completed, setCompleted] = useState("");
  const [retry, setRetry] = useState<PortfolioEvent>();
  const assets = useQuery({ queryKey: ["ledger-assets", ""], queryFn: () => ledgerApi.assets("") });
  const client = useQueryClient();
  const change = () => {
    void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
    void client.invalidateQueries({ queryKey: ["ledger"] });
  };
  const save = useMutation({
    mutationFn: portfolioEventApi.add,
    onSuccess: (_receipt, body) => {
      setCompleted(body.operationId);
      setOperationId(crypto.randomUUID());
      setRetry(undefined);
      change();
    },
    onError: (error, body) => {
      if (error instanceof WorkspaceError && error.uncertain) setRetry(body);
    },
  });
  const remove = useMutation({
    mutationFn: portfolioEventApi.remove,
    onSuccess: () => {
      setCompleted("");
      change();
    },
  });
  const transfer = action === "CASH_TRANSFER" || action === "SECURITY_TRANSFER";
  const fx = action === "FX_CONVERSION";
  const conversion = action === "SECURITY_CONVERSION";
  const needsAsset = action !== "CASH_TRANSFER" && !fx;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (retry) {
      save.mutate(retry);
      return;
    }
    const data = new FormData(event.currentTarget);
    const value = (key: string) => {
      const entry = data.get(key);
      return typeof entry === "string" ? entry.trim() : "";
    };
    save.mutate({
      action,
      accountId: account.id,
      operationId,
      day: value("day"),
      currency: value("currency"),
      targetAccountId: value("targetAccount") || null,
      targetCurrency: value("targetCurrency") || null,
      assetId: value("asset") || null,
      targetAssetId: value("targetAsset") || null,
      amount: value("amount"),
      targetAmount: value("targetAmount") || null,
    });
  };
  const instruments = assets.data?.map((asset) => (
    <option key={asset.id} value={asset.id}>
      {asset.symbol}
    </option>
  ));
  return (
    <details className="workspace-panel">
      <summary className="cursor-pointer font-semibold">
        Record transfer or corporate action
      </summary>
      <form className="mt-4 grid gap-4" onSubmit={submit}>
        <fieldset disabled={save.isPending || Boolean(retry)} className="grid gap-4 sm:grid-cols-3">
          <Field id="portfolio-event-action" label="Event">
            <select
              id="portfolio-event-action"
              className="workspace-field"
              value={action}
              onChange={(event) => setAction(event.target.value as EventAction)}
            >
              {Object.entries(eventActions).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          </Field>
          <Field id="portfolio-event-date" label="Event date">
            <Input id="portfolio-event-date" name="day" type="date" required />
          </Field>
          <Field id="portfolio-event-currency" label="Currency">
            <CurrencySelect
              id="portfolio-event-currency"
              name="currency"
              defaultValue={account.currency}
              required
            />
          </Field>
          {transfer && (
            <Field id="portfolio-event-target" label="Destination account">
              <select
                id="portfolio-event-target"
                name="targetAccount"
                className="workspace-field"
                required
              >
                <option value="">Choose an account</option>
                {accounts
                  .filter((entry) => entry.id !== account.id && entry.trackingMode !== "HOLDINGS")
                  .map((entry) => (
                    <option key={entry.id} value={entry.id}>
                      {entry.name}
                    </option>
                  ))}
              </select>
            </Field>
          )}
          {needsAsset && (
            <Field id="portfolio-event-asset" label="Instrument">
              <select id="portfolio-event-asset" name="asset" className="workspace-field" required>
                <option value="">Choose an instrument</option>
                {instruments}
              </select>
            </Field>
          )}
          {fx && (
            <Field id="portfolio-event-target-currency" label="Destination currency">
              <CurrencySelect id="portfolio-event-target-currency" name="targetCurrency" required />
            </Field>
          )}
          {conversion && (
            <Field id="portfolio-event-target-asset" label="Destination instrument">
              <select
                id="portfolio-event-target-asset"
                name="targetAsset"
                className="workspace-field"
                required
              >
                <option value="">Choose an instrument</option>
                {instruments}
              </select>
            </Field>
          )}
          <Field
            id="portfolio-event-amount"
            label={
              action === "SPLIT"
                ? "Split ratio"
                : needsAsset && (transfer || conversion || action === "OPTION_EXPIRY")
                  ? "Quantity"
                  : "Amount"
            }
          >
            <Input id="portfolio-event-amount" name="amount" inputMode="decimal" required />
          </Field>
          {(fx || conversion) && (
            <Field
              id="portfolio-event-received"
              label={fx ? "Received amount" : "Received quantity"}
            >
              <Input
                id="portfolio-event-received"
                name="targetAmount"
                inputMode="decimal"
                required
              />
            </Field>
          )}
        </fieldset>
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            {retry ? "Retry event" : "Save event"}
          </Button>
          {completed && (
            <Button
              variant="outline"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm("Remove the last recorded event?")) remove.mutate(completed);
              }}
            >
              Remove last event
            </Button>
          )}
        </div>
        <RequestError error={assets.error || save.error || remove.error} />
        {completed && <p role="status">Event recorded. Rebuild to publish it.</p>}
      </form>
    </details>
  );
}
