import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import {
  assetClasses,
  classLabel,
  planningApi,
  type Budget,
  type Goal,
  type Weights,
} from "@/api/planning";
import { workspaceApi, type Account } from "@/api/workspace";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Field, RequestError } from "./form-fields";
import { formText } from "./form-text";
import { useLedgerAccounts } from "./ledger-accounts";
import { usePortfolioSnapshot } from "./portfolio-snapshot";

function amount(value: string | null | undefined, currency: string) {
  if (value == null) return "Unavailable";
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(Number(value))} ${currency}`;
}

function workspacePeriod(timezone: string | null | undefined) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: timezone || "UTC", year: "numeric", month: "2-digit" }).formatToParts(new Date());
  const year = parts.find((part) => part.type === "year")?.value ?? "";
  const month = parts.find((part) => part.type === "month")?.value ?? "";
  return { year, month: `${year}-${month}` };
}

export function Planning() {
  const { isBalanceHidden } = useBalancePrivacy();
  if (isBalanceHidden)
    return (
      <div className="grid gap-3">
        <h1 className="workspace-title">Planning</h1>
        <p>Financial details are hidden while privacy mode is on.</p>
        <PrivacyToggle />
      </div>
    );
  return <PlanningContent />;
}

function PlanningContent() {
  const active = useLedgerAccounts(false);
  const accounts = active.data?.pages.flatMap((page) => page.items) ?? [];
  const settings = useQuery({ queryKey: ["planning", "settings"], queryFn: planningApi.settings });
  const currency = useQuery({
    queryKey: ["planning", "workspace"],
    queryFn: workspaceApi.getSettings,
  });
  const [params, updateParams] = useSearchParams();
  const requested = params.get("tab");
  const section = requested === "allocation" || requested === "spending" ? requested : "goals";
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3"><h1 className="workspace-title">Planning</h1><PrivacyToggle /></header>
      <nav className="flex flex-wrap gap-2" aria-label="Planning">
        {[
          ["allocation", "Allocation"],
          ["goals", "Goals and limits"],
          ["spending", "Spending"],
        ].map(([key, label]) => (
          <Button
            key={key}
            variant={section === key ? "secondary" : "ghost"}
            aria-pressed={section === key}
            onClick={() =>
              updateParams((current) => {
                current.set("tab", key);
                return current;
              })
            }
          >
            {label}
          </Button>
        ))}
      </nav>
      <RequestError error={settings.error || currency.error || active.error} />
      {settings.data && !currency.isPending && !currency.data?.baseCurrency && (
        <p>Set the workspace currency in Settings before saving a goal or budget.</p>
      )}
      {active.hasNextPage && section !== "allocation" && (
        <Button variant="outline" onClick={() => void active.fetchNextPage()}>
          Load more accounts
        </Button>
      )}
      {settings.data && section === "allocation" && (
        <Allocation weights={settings.data.targets.weights} />
      )}
      {settings.data && currency.data?.baseCurrency && section === "goals" && (
        <Goals
          goal={settings.data.goal}
          accounts={accounts}
          currency={currency.data.baseCurrency}
          timezone={currency.data.timezone}
        />
      )}
      {settings.data && currency.data?.baseCurrency && section === "spending" && (
        <Spending
          budget={settings.data.spending}
          accounts={accounts}
          currency={currency.data.baseCurrency}
          timezone={currency.data.timezone}
        />
      )}
    </div>
  );
}

function Allocation({ weights }: { weights: Weights }) {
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

function Goals({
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

function Spending({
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
  const [budgetError, setBudgetError] = useState("");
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
        onSubmit={(event) => {
          event.preventDefault();
          const value = formText(new FormData(event.currentTarget), "budget").trim();
          if (value && (!/^\d+(\.\d+)?$/.test(value) || Number(value) <= 0)) {
            setBudgetError("Enter a positive budget or leave it blank.");
            return;
          }
          setBudgetError("");
          save.mutate({
            accounts: selected.filter((id) => eligible.some((account) => account.id === id)),
            budget: value || null,
            currency,
          });
        }}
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
        <Field id="spending-budget" label={`Monthly budget (${currency})`} error={budgetError}>
          <input
            id="spending-budget"
            name="budget"
            className="workspace-field"
            inputMode="decimal"
            onChange={() => setBudgetError("")}
            defaultValue={budget?.currency === currency ? (budget.budget ?? undefined) : undefined}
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
