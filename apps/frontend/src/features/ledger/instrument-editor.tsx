import { instrumentKinds, ledgerApi } from "@/api/ledger";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { type FormEvent } from "react";
import { CurrencySelect, Field, RequestError } from "@/features/workspace/form-fields";
import { formText } from "@/features/workspace/form-text";


export function AssetEditor() {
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
