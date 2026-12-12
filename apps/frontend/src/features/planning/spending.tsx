import { useForm } from "react-hook-form";
import { planningApi, type Budget } from "@/api/planning";
import { type Account } from "@/api/workspace";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Field, RequestError } from "@/features/workspace/form-fields";

import { amount, workspacePeriod } from "./format";

export function Spending({
  budget,
  accounts,
  currency,
  timezone,
}: {
  budget: Budget | null;
  accounts: Account[];
  currency: string;
  timezone: string | null;
}) {
  const client = useQueryClient();
  const [month, setMonth] = useState(() => workspacePeriod(timezone).month);
  const eligible = accounts.filter(
    (row) => row.accountType === "CASH" || row.accountType === "CREDIT_CARD",
  );
  const [selected, setSelected] = useState(budget?.accounts ?? []);
  const { register, handleSubmit, clearErrors, setError, formState } = useForm<{ budget: string }>({
    defaultValues: { budget: budget?.currency === currency ? (budget.budget ?? "") : "" },
  });
  const currentMonth = /^(19\d\d|20\d\d)-(0[1-9]|1[0-2])$/.test(month);
  const report = useQuery({
    queryKey: ["planning", "spending", month],
    queryFn: () => planningApi.spending(month),
    enabled: Boolean(budget?.accounts.length && currentMonth),
    staleTime: 0,
  });
  const save = useMutation({
    mutationFn: planningApi.saveBudget,
    onSuccess: () => client.invalidateQueries({ queryKey: ["planning"] }),
  });
  return (
    <div className="grid gap-5">
      <form
        className="workspace-panel grid gap-4"
        onSubmit={handleSubmit(({ budget }) => {
          const value = budget.trim();
          if (value && (!/^\d+(\.\d+)?$/.test(value) || Number(value) <= 0)) {
            setError("budget", { message: "Enter a positive budget or leave it blank." });
            return;
          }
          clearErrors("budget");
          save.mutate({
            accounts: selected.filter((id) => eligible.some((account) => account.id === id)),
            budget: value || null,
            currency,
          });
        })}
      >
        <h2 className="text-lg font-semibold">Monthly spending budget</h2>
        <fieldset className="grid gap-2">
          <legend className="mb-2 text-sm font-medium">Spending accounts</legend>
          {eligible.map((row) => (
            <label key={row.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={selected.includes(row.id)}
                onChange={(event) => {
                  setSelected((prev) =>
                    event.target.checked ? [...prev, row.id] : prev.filter((id) => id !== row.id),
                  );
                }}
              />
              {row.name}
            </label>
          ))}
          {eligible.length === 0 && <p><Link className="underline" to="/settings/accounts">Add a cash or credit-card account</Link> first.</p>}
        </fieldset>
        <Field id="spending-budget" label={`Monthly budget (${currency})`} error={formState.errors.budget?.message}>
          <input
            id="spending-budget"
            className="workspace-field"
            inputMode="decimal"
            aria-invalid={Boolean(formState.errors.budget)}
            aria-describedby={formState.errors.budget ? "spending-budget-error" : undefined}
            {...register("budget", { onChange: () => clearErrors("budget") })}
          />
        </Field>
        <Button className="w-fit" type="submit" disabled={save.isPending}>
          Save budget
        </Button>
        {save.isSuccess && <p role="status">Budget saved.</p>}
      </form>
      <RequestError error={save.error || report.error} />
      <section className="workspace-panel grid gap-3">
        <h2 className="text-lg font-semibold">Spending report</h2>
        <p className="text-muted-foreground text-sm">Month: {month} · Timezone: {timezone ?? "Unavailable"} · Currency: {currency}</p>
        <p>
          In Activities, select Include in spending for purchases or fees to count in this report.
        </p>
        <Field id="spending-month" label="Month">
          <input
            id="spending-month"
            className="workspace-field w-48"
            type="month"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
          />
        </Field>
        {report.data && (
          <>
            <p>
              {report.data.missing ? "Known spending" : "Recorded spending"} {amount(report.data.knownSpending, currency)} across{" "}
              {report.data.entries} entries
            </p>
            {report.data.budget && (
              <p>Budget {amount(report.data.budget, currency)} · Remaining {amount(report.data.remaining, currency)}</p>
            )}
            {report.data.missing > 0 && (
              <p>{report.data.missing} entries are missing amounts or historical FX rates.</p>
            )}
          </>
        )}
      </section>
    </div>
  );
}
