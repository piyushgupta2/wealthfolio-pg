import { assetClasses, classLabel, planningApi, type Weights } from "@/api/planning";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Field, RequestError } from "@/features/workspace/form-fields";
import { usePortfolioSnapshot } from "@/features/portfolio/publication";

import { amount } from "./format";

export function Allocation({ weights }: { weights: Weights }) {
  const client = useQueryClient();
  const { snapshot } = usePortfolioSnapshot();
  const version = snapshot.data?.version;
  const [draft, setDraft] = useState<Weights>(weights);
  const [validation, setValidation] = useState("");
  const entered = Object.values(draft).filter((value): value is string => Boolean(value?.trim()));
  const sum = entered.reduce((total, entry) => total + Number(entry), 0);
  const validAmounts = entered.every((entry) => /^\d+(\.\d+)?$/.test(entry.trim()));
  const worksheet = useQuery({
    queryKey: ["planning", "worksheet", version],
    queryFn: () => planningApi.worksheet(version ?? ""),
    enabled: Boolean(version),
  });
  const save = useMutation({
    mutationFn: planningApi.saveTargets,
    onSuccess: () => client.invalidateQueries({ queryKey: ["planning"] }),
  });
  return (
    <div className="grid gap-5">
      <form
        className="workspace-panel grid gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!validAmounts || (entered.length > 0 && Math.abs(sum - 100) > 1e-8)) {
            setValidation(
              !validAmounts
                ? "Enter a non-negative percentage in each field."
                : "Allocation targets must add up to 100%.",
            );
            return;
          }
          setValidation("");
          const targets = Object.fromEntries(
            Object.entries(draft).filter(([, value]) => Boolean(value?.trim())),
          );
          save.mutate(targets);
        }}
      >
        <h2 className="text-lg font-semibold">Allocation targets</h2>
        <p>Enter percentages that add up to 100. Clear every field to remove targets.</p>
        <div className="grid gap-3 sm:grid-cols-3">
          {Object.entries(assetClasses).map(([kind, label], index) => (
            <Field key={kind} id={`target-${index}`} label={`${label} (%)`}>
              <input
                id={`target-${index}`}
                name={kind}
                className="workspace-field"
                inputMode="decimal"
                value={draft[kind as keyof Weights] ?? ""}
                aria-describedby="allocation-total"
                onChange={(event) => {
                  setValidation("");
                  const value = event.target.value;
                  setDraft((previous) => ({ ...previous, [kind]: value }));
                }}
              />
            </Field>
          ))}
        </div>
        <p id="allocation-total" role="status">
          {validAmounts
            ? `Current total ${new Intl.NumberFormat(undefined, { maximumFractionDigits: 8 }).format(sum)}%` +
              (entered.length && Math.abs(sum - 100) > 1e-8
                ? ` · ${sum < 100 ? "Add" : "Remove"} ${Number(Math.abs(100 - sum).toFixed(8))} percentage points`
                : "")
            : "Check the percentage fields."}
        </p>
        {validation && (
          <p role="alert" className="text-destructive">
            {validation}
          </p>
        )}
        <Button type="submit" className="w-fit" disabled={save.isPending}>
          Save targets
        </Button>
        {save.isSuccess && <p role="status">Targets saved.</p>}
      </form>
      <RequestError error={save.error || worksheet.error || snapshot.error} />
      <section className="workspace-panel grid gap-3">
        <h2 className="text-lg font-semibold">Rebalance worksheet</h2>
        {snapshot.data?.asOf && <p className="text-muted-foreground text-sm">Valued as of {snapshot.data.asOf}{snapshot.data.pending ? " · Portfolio changes pending publication" : ""}. Percentages are rounded to two decimal places; adjustments are estimates, not orders.</p>}
        {!version && <p>Publish a portfolio on the <Link className="underline" to="/dashboard">Overview</Link> to calculate adjustments.</p>}
        {worksheet.data && worksheet.data.rows.length === 0 && (
          <p>
            Adjustments require targets and complete published balances with no negative asset
            classes.
          </p>
        )}
        {!!worksheet.data?.rows.length && (
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm">
              <thead>
                <tr>
                  <th scope="col" className="text-start">
                    Asset class
                  </th>
                  <th scope="col" className="text-end">
                    Current
                  </th>
                  <th scope="col" className="text-end">
                    Target
                  </th>
                  <th scope="col" className="text-end">
                    Difference
                  </th>
                  <th scope="col" className="text-end">
                    Adjustment
                  </th>
                </tr>
              </thead>
              <tbody>
                {worksheet.data.rows.map((row) => (
                  <tr key={row.kind}>
                    <th scope="row" className="py-2 text-start">
                      {classLabel(row.kind)}
                    </th>
                    <td className="text-end">{Number(row.weight).toFixed(2)}%</td>
                    <td className="text-end">{Number(row.targetWeight).toFixed(2)}%</td>
                    <td className="text-end">{(Number(row.weight) - Number(row.targetWeight)).toFixed(2)} pp</td>
                    <td className="text-end">{amount(row.adjustment, worksheet.data.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
