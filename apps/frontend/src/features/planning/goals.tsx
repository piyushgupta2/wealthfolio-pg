import { planningApi, type Goal } from "@/api/planning";
import { type Account } from "@/api/workspace";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Field, RequestError } from "@/features/workspace/form-fields";
import { formText } from "@/features/workspace/form-text";
import { usePortfolioSnapshot } from "@/features/portfolio/publication";

import { amount, workspacePeriod } from "./format";

export function Goals({
  goal,
  accounts,
  currency,
  timezone,
}: {
  goal: Goal | null;
  accounts: Account[];
  currency: string;
  timezone: string | null;
}) {
  const client = useQueryClient();
  const [year, setYear] = useState(() => workspacePeriod(timezone).year);
  const [selected, setSelected] = useState(goal?.accountId ?? "");
  const [errors, setErrors] = useState<{ target?: string; limit?: string; account?: string }>({});
  const account = accounts.find((row) => row.id === selected);
  const { snapshot } = usePortfolioSnapshot();
  const report = useQuery({
    queryKey: ["planning", "goal", year, snapshot.data?.version],
    queryFn: () => planningApi.progress(year),
    enabled: Boolean(goal && /^\d{4}$/.test(year) && Number(year) >= 1900 && Number(year) <= 9998),
    staleTime: 0,
  });
  const save = useMutation({
    mutationFn: (data: Goal) => planningApi.saveGoal(data),
    onSuccess: () => client.invalidateQueries({ queryKey: ["planning"] }),
  });
  const remove = useMutation({
    mutationFn: planningApi.removeGoal,
    onSuccess: () => client.invalidateQueries({ queryKey: ["planning"] }),
  });
  return (
    <div className="grid gap-5">
      <form
        className="workspace-panel grid gap-4"
        key={goal?.accountId ?? "new"}
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          const target = formText(form, "target").trim();
          const limit = formText(form, "limit").trim();
          const positive = (value: string) => /^\d+(\.\d+)?$/.test(value) && Number(value) > 0;
          const next = {
            account: account ? undefined : "Choose an active account.",
            target: positive(target) ? undefined : "Enter a positive goal amount.",
            limit:
              !limit || positive(limit)
                ? undefined
                : "Enter a positive annual limit or leave it blank.",
          };
          setErrors(next);
          if (!account || next.target || next.limit) return;
          save.mutate({
            name: formText(form, "name"),
            accountId: account.id,
            currency,
            target,
            annualLimit: limit || null,
            limitCurrency: account.currency,
          });
        }}
      >
        <h2 className="text-lg font-semibold">Savings goal</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field id="goal-name" label="Goal name">
            <input
              id="goal-name"
              name="name"
              className="workspace-field"
              required
              maxLength={64}
              defaultValue={goal?.name}
            />
          </Field>
          <Field id="goal-account" label="Account" error={errors.account}>
            <select
              id="goal-account"
              className="workspace-field"
              value={selected}
              required
              onChange={(event) => setSelected(event.target.value)}
            >
              <option value="">Choose an account</option>
              {accounts.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </select>
          </Field>
          <Field id="goal-target" label={`Goal amount (${currency})`} error={errors.target}>
            <input
              id="goal-target"
              name="target"
              className="workspace-field"
              inputMode="decimal"
              required
              defaultValue={goal?.currency === currency ? goal.target : undefined}
            />
          </Field>
          <Field
            id="goal-limit"
            error={errors.limit}
            label={
              account
                ? `Annual contribution limit (${account.currency})`
                : "Annual contribution limit"
            }
          >
            <input
              id="goal-limit"
              name="limit"
              className="workspace-field"
              inputMode="decimal"
              key={account?.currency}
              defaultValue={
                goal?.limitCurrency === account?.currency
                  ? (goal?.annualLimit ?? undefined)
                  : undefined
              }
            />
          </Field>
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            Save goal
          </Button>
          {goal && (
            <Button
              type="button"
              variant="outline"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm("Remove this savings goal?")) remove.mutate();
              }}
            >
              Remove goal
            </Button>
          )}
        </div>
        {save.isSuccess && goal && <p role="status">Goal saved.</p>}
      </form>
      <RequestError error={report.error || save.error || remove.error} />
      {goal && (
        <section className="workspace-panel grid gap-3">
          <h2 className="text-lg font-semibold">{goal.name}</h2>
          <p className="text-muted-foreground text-sm">Account: {accounts.find((item) => item.id === goal.accountId)?.name ?? "Unavailable account"} · Goal currency: {goal.currency}{goal.annualLimit ? ` · Annual limit: ${amount(goal.annualLimit, goal.limitCurrency)} per calendar year` : ""}</p>
          <p>
            Published progress {amount(report.data?.value, goal.currency)} of{" "}
            {amount(goal.target, goal.currency)}
          </p>
          {report.data?.asOf && <p className="text-muted-foreground text-sm">Valued as of {report.data.asOf}{snapshot.data?.pending ? " · Portfolio changes pending publication" : ""}</p>}
          <Field id="contribution-year" label="Contribution year">
            <input
              id="contribution-year"
              className="workspace-field w-36"
              type="number"
              min={1900}
              max={9998}
              value={year}
              onChange={(event) => setYear(event.target.value)}
            />
          </Field>
          <p>Gross posted deposits {amount(report.data?.contributed, goal.limitCurrency)}</p>
          {goal.annualLimit && (
            <p>Remaining limit {amount(report.data?.remaining, goal.limitCurrency)}</p>
          )}
          {!!report.data?.missing && (
            <p>{report.data.missing} deposits need an amount or historical FX rate.</p>
          )}
        </section>
      )}
    </div>
  );
}
