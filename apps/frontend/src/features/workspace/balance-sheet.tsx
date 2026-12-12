import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { balanceApi, balanceKinds, type BalanceItem } from "@/api/balance-sheet";
import { marketPollInterval, portfolioQueries } from "@/features/portfolio/queries";
import { marketApi } from "@/api/market";
import { WorkspaceError } from "@/api/workspace";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useAmountFormatting, useDateFormatting } from "@wealthfolio/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { CurrencySelect, Field, RequestError } from "./form-fields";
import { formText } from "./form-text";
import { usePortfolioSnapshot } from "@/features/portfolio/publication";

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
  const { snapshot } = usePortfolioSnapshot();
  const amounts = useAmountFormatting();
  const dates = useDateFormatting();
  const publication = snapshot.data;
  const overview = useQuery(portfolioQueries.overview(publication?.version));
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
  const addFields: Record<string, string> = add.error instanceof WorkspaceError
    ? { ...add.error.fields, ...(add.error.status === 422 && add.error.message.startsWith("Choose a date") ? { day: add.error.message } : {}) }
    : {};
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3"><h1 className="workspace-title">Balance sheet</h1><PrivacyToggle /></header>
      <section className="workspace-panel grid gap-2" aria-label="Published net worth">
        <h2 className="text-muted-foreground text-sm">Published net worth</h2>
        <p className="text-2xl font-semibold tabular-nums">{overview.data?.publishedNetWorth != null && publication?.baseCurrency ? amounts.formatAmount(overview.data.publishedNetWorth, publication.baseCurrency) : "Unavailable"}</p>
        <p className="text-muted-foreground text-sm">{publication?.asOf ? `Valued as of ${dates.formatCalendarDate(publication.asOf)}` : "No completed valuation"}{publication?.pending ? " · Changes pending publication" : ""}</p>
        <Link to="/dashboard" className="w-fit text-sm underline">View current estimate on Overview</Link>
      </section>
      {publication?.balanceStatement && publication.baseCurrency ? (
        <section className="grid gap-4 sm:grid-cols-2" aria-label="Published balance statement">
          {([ ["Assets", publication.balanceStatement.assets, publication.balanceStatement.assetTotal], ["Liabilities", publication.balanceStatement.liabilities, publication.balanceStatement.liabilityTotal] ] as const).map(([label, entries, total]) => (
            <div className="workspace-panel grid content-start gap-3" key={label}>
              <h2 className="font-semibold">{label}</h2>
              <dl className="grid gap-2 text-sm">{Object.entries(entries).map(([name, value]) => <div className="flex justify-between gap-3" key={name}><dt>{name}</dt><dd className="tabular-nums">{amounts.formatAmount(value, publication.baseCurrency!)}</dd></div>)}
                <div className="border-border flex justify-between gap-3 border-t pt-2 font-semibold"><dt>Total {label.toLowerCase()}</dt><dd className="tabular-nums">{amounts.formatAmount(total, publication.baseCurrency!)}</dd></div>
              </dl>
            </div>
          ))}
          <p className="text-muted-foreground text-sm sm:col-span-2">Assets less liabilities equal published net worth. Values use the publication's exchange rates; in-transit transfers are shown separately.</p>
        </section>
      ) : publication?.version ? <p className="text-muted-foreground text-sm">The published breakdown is unavailable. A rebuild can produce it when all required valuations and exchange rates are available.</p> : null}
      <p className="text-muted-foreground text-sm">Manual assets and loans enter net worth after a portfolio rebuild.</p>
      <RequestError error={items.error || add.error || overview.error || snapshot.error} />
      {([false, true] as const).map((loans) => <section className="workspace-panel" key={String(loans)}>
        <h2 className="font-semibold">{loans ? "Manual liabilities" : "Manual assets"}</h2>
        <p className="text-muted-foreground text-xs">Latest recorded values; changes require publication.</p>
        <ul className="divide-border divide-y" aria-label={loans ? "Manual liabilities" : "Manual assets"}>
        {items.data?.filter((item) => (item.kind === "LOAN") === loans).map((item) => {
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
                {last ? `${amounts.formatAmount(last.value, item.currency)} · ${dates.formatCalendarDate(last.day)}` : "Valuation unavailable"}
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
        {items.data?.filter((item) => (item.kind === "LOAN") === loans).length === 0 && <li className="py-3">{loans ? "No manual liabilities." : "No manual assets yet. Add one and rebuild to include it in published net worth."}</li>}
        </ul>
      </section>)}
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
          <Field id="balance-name" label="Name" error={addFields.name}>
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
          <Field id="balance-currency" label="Currency" error={addFields.currency}>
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
          <ValuationFields prefix="new-balance" loan={kind === "LOAN"} errors={addFields} />
        </div>
        <Button type="submit" className="w-fit" disabled={add.isPending}>
          Add item
        </Button>
        {add.isSuccess && <p role="status">Item added. Rebuild to include it in published net worth.</p>}
      </form>
    </div>
  );
}

function ValuationFields({ prefix, loan, errors = {} }: { prefix: string; loan: boolean; errors?: Record<string, string> }) {
  return (
    <>
      <Field id={`${prefix}-day`} label="Value date" error={errors.day}>
        <input className="workspace-field" id={`${prefix}-day`} name="day" type="date" required />
      </Field>
      <Field id={`${prefix}-value`} label={loan ? "Outstanding balance" : "Value"} error={errors.value}>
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
  const fields = save.error instanceof WorkspaceError
    ? { ...save.error.fields, ...(save.error.status === 422 && save.error.message.startsWith("Choose a date") ? { day: save.error.message } : {}) }
    : {};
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
        <ValuationFields prefix="update-balance" loan={item.kind === "LOAN"} errors={fields} />
      </div>
      <Button type="submit" className="w-fit" disabled={save.isPending}>
        Save valuation
      </Button>
      <RequestError error={save.error} />
      {save.isSuccess && <p role="status">Valuation saved. Rebuild to include it in published net worth.</p>}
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
  const { snapshot } = usePortfolioSnapshot();
  const version = snapshot.data?.version;
  const checks = useQuery({ queryKey: ["health"], queryFn: balanceApi.health, staleTime: 0 });
  const sources = useQuery({
    ...portfolioQueries.overview(version),
    refetchInterval: marketPollInterval,
  });
  const refresh = useQuery({ queryKey: ["health", "market-status"], queryFn: marketApi.status });
  const direction = new URLSearchParams(location.search).get("dir");
  const freshness = sources.data?.sourceFreshness;
  const refreshState = refresh.data?.state;
  const refreshExpired = refreshState === "expired";
  const refreshFailed = refreshState === "failed" || (refresh.data?.failed ?? 0) > 0;
  const refreshHealthy = refresh.isSuccess && !refreshFailed &&
    (refreshState === "idle" || refreshState === "complete");
  const allClear = checks.data?.issues.length === 0 && !checks.data.publicationChecksPending &&
    refreshHealthy &&
    freshness?.length === 3 && freshness.every((source) => source.missing === 0 && ["current", "closed", "not_required"].includes(source.status));
  const statusLabels: Partial<Record<string, string>> = { current: "Current", closed: "Market closed · expected", not_required: "Not required", overdue: "Overdue", unavailable: "Unavailable", unknown: "Status unknown" };
  const sourceLabels: Partial<Record<string, string>> = { fx: "Exchange rates", stocks: "Stocks", funds: "Mutual fund NAV" };
  const instant = (value: string) => `${new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(new Date(value))} UTC`;
  return (
    <div className="grid gap-5">
      <h1 className="workspace-title">Data health</h1>
      <RequestError error={checks.error || snapshot.error || sources.error || refresh.error} />
      <section className="workspace-panel grid gap-2" aria-label="Publication status">
        <h2 className="font-semibold">Latest complete valuation</h2>
        <p>{snapshot.data?.asOf ? `Valued as of ${snapshot.data.asOf}` : "No valuation published"}</p>
        {refresh.data?.state === "complete" && refresh.data.updatedAt && <p className="text-muted-foreground text-sm">Last completed market refresh: {instant(refresh.data.updatedAt)} · {refresh.data.completed} completed, {refresh.data.failed} failed</p>}
        {(refreshExpired || refreshFailed) && <p role="alert" className="text-destructive text-sm">
          {refreshExpired ? "The latest market refresh expired." : "The latest market refresh had failures."}{" "}
          <Link className="underline" to="/markets">Review market data</Link>.
        </p>}
      </section>
      <section className="grid gap-3 sm:grid-cols-3" aria-label="Market source health">
        {!version && <p>Publish a portfolio to check its required sources.</p>}
        {version && sources.isPending && <p role="status">Checking market sources…</p>}
        {freshness?.map((source) => <article className="workspace-panel grid content-start gap-2" key={source.kind}>
          <h2 className="font-semibold">{sourceLabels[source.kind] ?? source.kind}</h2>
          <p className={source.status === "overdue" || source.status === "unavailable" ? "text-destructive" : "text-muted-foreground"}>{source.kind === "funds" && source.status === "closed" ? "Within expected NAV schedule" : (statusLabels[source.status] ?? "Status unknown")}</p>
          <p className="text-muted-foreground text-sm">{source.oldestDay ? `Effective ${source.oldestDay}${source.newestDay && source.newestDay !== source.oldestDay ? ` to ${source.newestDay}` : ""}` : "Effective date unavailable"}</p>
          {source.oldestObservedAt && <p className="text-muted-foreground text-sm">Observed {instant(source.oldestObservedAt)}{source.newestObservedAt && source.newestObservedAt !== source.oldestObservedAt ? ` to ${instant(source.newestObservedAt)}` : ""}</p>}
          {source.missing > 0 && <p className="text-sm">{source.missing} of {source.total} observations unavailable.</p>}
          {(source.missing > 0 || (["overdue", "unavailable", "unknown"] as const).some((status) => status === source.status)) && <Link className="w-fit text-sm underline" to={source.kind === "fx" ? "/markets?kind=fx" : "/markets"}>Review market data</Link>}
        </article>)}
      </section>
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
      {allClear && (
        <p role="status">No issues found in the published portfolio and required market sources.</p>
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
