import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { balanceApi, balanceKinds, type BalanceItem } from "@/api/balance-sheet";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { CurrencySelect, Field, RequestError } from "./form-fields";
import { formText } from "./form-text";

export function BalanceSheet() {
  const { isBalanceHidden } = useBalancePrivacy();
  if (isBalanceHidden)
    return (
      <div className="grid gap-3">
        <h1 className="workspace-title">Balance sheet</h1>
        <p>Financial details are hidden while privacy mode is on.</p>
        <PrivacyToggle />
      </div>
    );
  return <BalanceSheetContent />;
}

function BalanceSheetContent() {
  const client = useQueryClient();
  const [params, changeParams] = useSearchParams();
  const [kind, setKind] = useState<keyof typeof balanceKinds>("PROPERTY");
  const [id, setId] = useState(() => crypto.randomUUID());
  const items = useQuery({ queryKey: ["balance-sheet"], queryFn: balanceApi.items });
  const selected = items.data?.find((item) => item.id === params.get("item"));
  const byId = new Map(items.data?.map((item) => [item.id, item]));
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["balance-sheet"] });
    void client.invalidateQueries({ queryKey: ["health"] });
    void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
  };
  const add = useMutation({
    mutationFn: balanceApi.create,
    onSuccess: (item) => {
      setId(crypto.randomUUID());
      changeParams((previous) => {
        previous.set("item", item.id);
        return previous;
      });
      refresh();
    },
  });
  return (
    <div className="grid gap-5">
      <h1 className="workspace-title">Balance sheet</h1>
      <p>Assets and loans enter net worth when the portfolio is rebuilt.</p>
      <RequestError error={items.error || add.error} />
      <ul className="workspace-panel divide-border divide-y" aria-label="Assets and loans">
        {items.data?.map((item) => {
          const last = item.valuations.at(-1);
          return (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <p className="font-semibold">{item.name}</p>
                <p className="text-muted-foreground text-sm">
                  {balanceKinds[item.kind]}
                  {item.linkedAssetId &&
                    ` · ${byId.get(item.linkedAssetId)?.name ?? "Linked asset"}`}
                </p>
              </div>
              <span>
                {last?.value} {item.currency} · {last?.day}
              </span>
              <Button
                variant="outline"
                onClick={() =>
                  changeParams((previous) => {
                    previous.set("item", item.id);
                    return previous;
                  })
                }
              >
                Update {item.name}
              </Button>
            </li>
          );
        })}
        {items.data?.length === 0 && <li>No assets or loans recorded.</li>}
      </ul>
      {selected && <UpdateValuation key={selected.id} item={selected} refresh={refresh} />}
      <form
        className="workspace-panel grid gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          const value = new FormData(event.currentTarget);
          add.mutate({
            id,
            kind,
            name: formText(value, "name"),
            currency: formText(value, "currency"),
            linkedAssetId: kind === "LOAN" ? formText(value, "linked") || null : null,
            initial: { day: formText(value, "day"), value: formText(value, "value") },
          });
        }}
      >
        <h2 className="text-lg font-semibold">Add an asset or loan</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="balance-name" label="Name">
            <input
              id="balance-name"
              name="name"
              className="workspace-field"
              required
              maxLength={64}
            />
          </Field>
          <Field id="balance-kind" label="Type">
            <select
              id="balance-kind"
              value={kind}
              className="workspace-field"
              onChange={(event) => {
                const next = event.target.value as keyof typeof balanceKinds;
                setKind(next);
              }}
            >
              {Object.entries(balanceKinds).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field id="balance-currency" label="Currency">
            <CurrencySelect id="balance-currency" name="currency" required />
          </Field>
          {kind === "LOAN" && (
            <Field id="balance-linked" label="Linked asset">
              <select id="balance-linked" name="linked" className="workspace-field">
                <option value="">None</option>
                {items.data
                  ?.filter((item) => item.kind !== "LOAN")
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
              </select>
            </Field>
          )}
          <ValuationFields prefix="new-balance" loan={kind === "LOAN"} />
        </div>
        <Button type="submit" className="w-fit" disabled={add.isPending}>
          Add item
        </Button>
        {add.isSuccess && <p role="status">Item added.</p>}
      </form>
    </div>
  );
}

function ValuationFields({ prefix, loan }: { prefix: string; loan: boolean }) {
  return (
    <>
      <Field id={`${prefix}-day`} label="Value date">
        <input className="workspace-field" id={`${prefix}-day`} name="day" type="date" required />
      </Field>
      <Field id={`${prefix}-value`} label={loan ? "Outstanding balance" : "Value"}>
        <input
          className="workspace-field"
          id={`${prefix}-value`}
          name="value"
          inputMode="decimal"
          maxLength={65}
          required
        />
      </Field>
    </>
  );
}

function UpdateValuation({ item, refresh }: { item: BalanceItem; refresh: () => void }) {
  const save = useMutation({
    mutationFn: (form: FormData) =>
      balanceApi.value(item.id, {
        day: formText(form, "day"),
        value: formText(form, "value"),
        version: item.version,
      }),
    onSuccess: refresh,
  });
  return (
    <form
      className="workspace-panel grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(new FormData(event.currentTarget));
      }}
    >
      <h2 className="text-lg font-semibold">Update {item.name}</h2>
      <details>
        <summary className="cursor-pointer text-sm">Valuation history</summary>
        <ul className="mt-2 grid gap-1 text-sm">
          {[...item.valuations].reverse().map((row) => (
            <li key={row.day}>
              {row.day} · {row.value} {item.currency}
            </li>
          ))}
        </ul>
      </details>
      <div className="grid gap-3 sm:grid-cols-2">
        <ValuationFields prefix="update-balance" loan={item.kind === "LOAN"} />
      </div>
      <Button type="submit" className="w-fit" disabled={save.isPending}>
        Save valuation
      </Button>
      <RequestError error={save.error} />
      {save.isSuccess && <p role="status">Valuation saved.</p>}
    </form>
  );
}

const checkLabels: Record<string, string> = {
  tracking_mode: "Choose how this account is tracked",
  stale_balance: "Record a current value",
  missing_observation: "Add a holdings observation",
  missing_price: "Add the missing price",
  missing_fx: "Add the missing exchange rate",
};

export function DataHealth() {
  const location = useLocation();
  const checks = useQuery({ queryKey: ["health"], queryFn: balanceApi.health, staleTime: 0 });
  const direction = new URLSearchParams(location.search).get("dir");
  return (
    <div className="grid gap-5">
      <h1 className="workspace-title">Data health</h1>
      <RequestError error={checks.error} />
      {checks.isPending && <p role="status">Checking portfolio data…</p>}
      {checks.data?.publicationChecksPending && (
        <p role="status">
          Holdings, price and FX checks are pending.{" "}
          <Link className="underline" to="/dashboard">
            Rebuild the portfolio
          </Link>{" "}
          to publish current values.
        </p>
      )}
      {checks.data?.issues.length === 0 && !checks.data.publicationChecksPending && (
        <p role="status">No issues found.</p>
      )}
      {checks.data && checks.data.issues.length > 0 && (
        <ul className="workspace-panel divide-border divide-y">
          {checks.data.issues.map((issue, index) => {
            const path = new URL(issue.repairPath, window.location.origin);
            if (direction) path.searchParams.set("dir", direction);
            return (
              <li
                className="flex flex-wrap items-center justify-between gap-2 py-3"
                key={`${issue.code}-${issue.subject}-${index}`}
              >
                <span>{issue.subject}</span>
                <Link className="underline" to={path.pathname + path.search}>
                  {checkLabels[issue.code] ?? "Review"}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
