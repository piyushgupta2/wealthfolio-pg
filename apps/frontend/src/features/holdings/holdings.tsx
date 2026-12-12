import { PortfolioStatus } from "@/features/portfolio/portfolio-status";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { useSearchParams } from "react-router-dom";
import { ledgerApi } from "@/api/ledger";
import {
  portfolioApi,
  type CostBasisMethod,
  type Observation,
  type Section,
} from "@/api/portfolio";
import { WorkspaceError, type Account } from "@/api/workspace";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useState } from "react";
import { CurrencySelect, Field, RequestError } from "@/features/workspace/form-fields";
import { includeSelectedAccount, isAccountUnavailable, useLedgerAccount, useLedgerAccounts } from "@/features/ledger/accounts";
import { AllPortfolioPositions } from "./portfolio-positions";
import { PortfolioEvents } from "@/features/ledger/portfolio-events";
import { running, usePortfolioRebuild, usePortfolioSnapshot } from "@/features/portfolio/publication";

const labels: Record<Section, string> = {
  holdings: "Positions",
  lots: "Open lots",
  disposals: "Disposals",
};

function PositionPages({ account, version }: { account: string; version: string }) {
  const [section, setSection] = useState<Section>("lots");
  const { isBalanceHidden } = useBalancePrivacy();
  const page = useInfiniteQuery({
    queryKey: ["portfolio", version, account, section],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => portfolioApi.page(account, version, section, pageParam),
    getNextPageParam: (result) => result.nextPage,
  });
  const items = page.data?.pages.flatMap((item) => item.items) ?? [];
  return (
    <section className="workspace-panel grid gap-4" aria-label="Published holdings">
      <div className="flex flex-wrap gap-2">
        {(["lots", "disposals"] as const).map((item) => (
          <Button
            key={item}
            variant={item === section ? "secondary" : "ghost"}
            aria-pressed={item === section}
            onClick={() => setSection(item)}
          >
            {labels[item]}
          </Button>
        ))}
      </div>
      <RequestError error={page.error} />
      {page.isSuccess && !items.length && (
        <p>No {labels[section].toLowerCase()} in this version.</p>
      )}
      {items.length > 0 && (
        <ul className="divide-border divide-y">
          {items.map((item, index) => (
            <li
              className="flex flex-wrap items-center justify-between gap-2 py-3"
              key={`${item.assetId}-${index}`}
            >
              <div>
                <h3 className="font-semibold">{item.symbol ?? "Unknown instrument"}</h3>
                <p className="text-muted-foreground text-sm">
                  {section === "disposals" && (
                    <>
                      Acquired {item.acquired} · Sold {item.day} ·{" "}
                    </>
                  )}
                  {section === "lots" && <>Acquired {item.day} · </>}
                  {isBalanceHidden ? "Hidden" : `${item.quantity} units`}
                </p>
              </div>
              <p className="text-sm">
                Basis{" "}
                {isBalanceHidden
                  ? "Hidden"
                  : `${item.basis ?? "unavailable"} ${item.basisCurrency ?? item.currency ?? ""}`}
              </p>
              {section === "holdings" && (
                <p className="text-sm">
                  Value{" "}
                  {isBalanceHidden
                    ? "Hidden"
                    : `${item.marketValue ?? "unavailable"} ${item.currency ?? ""}`}
                </p>
              )}
              {section === "disposals" && (
                <p className="text-sm">
                  Gain{" "}
                  {isBalanceHidden
                    ? "Hidden"
                    : `${item.gain ?? "unavailable"} ${item.currency ?? ""}`}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {page.hasNextPage && (
        <Button
          variant="outline"
          disabled={page.isFetchingNextPage}
          onClick={() => void page.fetchNextPage()}
        >
          Load more
        </Button>
      )}
    </section>
  );
}

const blankObservationData: Observation = { positions: [], cash: {}, contributions: {} };
const blankObservation = { ...blankObservationData, version: "new" };

function ObservationEditor({ account }: { account: Account }) {
  const [params] = useSearchParams();
  const [day, setDay] = useState(params.get("day") ?? new Date().toISOString().slice(0, 10));
  const selected = useQuery({
    queryKey: ["observation", account.id, day],
    queryFn: async () => {
      try {
        return await portfolioApi.getObservation(account.id, day);
      } catch (error) {
        if (
          error instanceof WorkspaceError &&
          error.status === 404 &&
          error.message === "There is no observation for this account and date."
        )
          return blankObservation;
        throw error;
      }
    },
    enabled: Boolean(day),
    staleTime: Infinity,
  });
  return (
    <section className="workspace-panel grid gap-4" aria-label="Observed holdings">
      <h2 className="font-semibold">Observed holdings</h2>
      <Field id="snapshot-day" label="Snapshot date">
        <Input
          id="snapshot-day"
          type="date"
          value={day}
          required
          onChange={(event) => setDay(event.target.value)}
        />
      </Field>
      {day && selected.isFetching && <p role="status">Loading saved snapshot…</p>}
      <RequestError error={selected.error} />
      {selected.isError && (
        <Button className="w-fit" variant="outline" onClick={() => void selected.refetch()}>
          Retry loading snapshot
        </Button>
      )}
      {day && selected.data && !selected.isError && (
        <ObservationForm
          key={`${day}-${selected.data.version}`}
          account={account}
          day={day}
          original={selected.data}
          reload={() => void selected.refetch()}
        />
      )}
    </section>
  );
}

function ObservationForm({
  account,
  day,
  original,
  reload,
}: {
  account: Account;
  day: string;
  original: Observation & { version: string };
  reload: () => void;
}) {
  const client = useQueryClient();
  const [positions, setPositions] = useState(original.positions);
  const [cash, setCash] = useState(original.cash[account.currency] ?? "");
  const [contribution, setContribution] = useState(original.contributions[account.currency] ?? "");
  const assets = useQuery({ queryKey: ["ledger-assets", ""], queryFn: () => ledgerApi.assets("") });
  const save = useMutation({
    mutationFn: ({ action, data }: { action: "save" | "clear" | "delete"; data: Observation }) =>
      action === "delete"
        ? portfolioApi.deleteObservation(account.id, day, original.version)
        : portfolioApi.saveObservation(
            account.id,
            day,
            action === "clear" ? blankObservationData : data,
            original.version,
            action === "clear",
          ),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
      void client.invalidateQueries({ queryKey: ["observation", account.id, day] });
    },
  });
  const currentCash = Object.fromEntries(
    Object.entries(original.cash).filter(([code]) => code !== account.currency),
  );
  const currentContributions = Object.fromEntries(
    Object.entries(original.contributions).filter(([code]) => code !== account.currency),
  );
  const data = {
    positions,
    cash: { ...currentCash, ...(cash ? { [account.currency]: cash } : {}) },
    contributions: {
      ...currentContributions,
      ...(contribution ? { [account.currency]: contribution } : {}),
    },
  };
  const empty =
    !positions.length && !Object.keys(data.cash).length && !Object.keys(data.contributions).length;
  const stale = save.error instanceof WorkspaceError && save.error.status === 409;
  const changed =
    cash !== (original.cash[account.currency] ?? "") ||
    contribution !== (original.contributions[account.currency] ?? "") ||
    JSON.stringify(positions) !== JSON.stringify(original.positions);
  const edit = (index: number, changes: Partial<Observation["positions"][number]>) =>
    setPositions((rows) => rows.map((row, i) => (i === index ? { ...row, ...changes } : row)));
  return (
    <form
      className="grid gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (stale || save.isPending || !changed || empty) return;
        save.mutate({ action: "save", data });
      }}
    >
      <p className="text-muted-foreground text-sm">
        {original.version === "new"
          ? "No snapshot exists for this date."
          : "Editing the saved snapshot."}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="snapshot-cash" label={`Cash in ${account.currency}`}>
          <Input
            id="snapshot-cash"
            inputMode="decimal"
            value={cash}
            onChange={(event) => setCash(event.target.value)}
          />
        </Field>
        <Field id="snapshot-contribution" label={`Net contributions in ${account.currency}`}>
          <Input
            id="snapshot-contribution"
            inputMode="decimal"
            value={contribution}
            onChange={(event) => setContribution(event.target.value)}
          />
        </Field>
      </div>
      {positions.map((row, index) => (
        <div className="grid gap-3 sm:grid-cols-5" key={index}>
          <Field id={`observed-asset-${index}`} label="Instrument">
            <select
              id={`observed-asset-${index}`}
              className="workspace-field"
              required
              value={row.assetId}
              onChange={(event) => {
                const asset = assets.data?.find((item) => item.id === event.target.value);
                edit(index, {
                  assetId: event.target.value,
                  currency: asset?.currency ?? account.currency,
                });
              }}
            >
              <option value="">Choose an instrument</option>
              {row.assetId && !assets.data?.some((asset) => asset.id === row.assetId) && (
                <option value={row.assetId}>{row.assetId}</option>
              )}
              {assets.data?.map((asset) => (
                <option value={asset.id} key={asset.id}>
                  {asset.symbol}
                </option>
              ))}
            </select>
          </Field>
          <Field id={`observed-currency-${index}`} label="Currency">
            <CurrencySelect
              id={`observed-currency-${index}`}
              value={row.currency}
              required
              onChange={(event) => edit(index, { currency: event.target.value })}
            />
          </Field>
          <Field id={`observed-quantity-${index}`} label="Quantity">
            <Input
              id={`observed-quantity-${index}`}
              value={row.quantity}
              required
              inputMode="decimal"
              onChange={(event) => edit(index, { quantity: event.target.value })}
            />
          </Field>
          <Field id={`observed-basis-${index}`} label="Total basis">
            <Input
              id={`observed-basis-${index}`}
              value={row.basis ?? ""}
              inputMode="decimal"
              onChange={(event) => edit(index, { basis: event.target.value || null })}
            />
          </Field>
          <Button
            type="button"
            variant="ghost"
            className="self-end"
            onClick={() => setPositions((items) => items.filter((_, i) => i !== index))}
          >
            Remove position
          </Button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          disabled={positions.length >= 25}
          onClick={() =>
            setPositions((items) => [
              ...items,
              { assetId: "", currency: account.currency, quantity: "", basis: null },
            ])
          }
        >
          Add position
        </Button>
        <Button type="submit" disabled={!changed || empty || stale || save.isPending}>
          Save snapshot
        </Button>
        {original.version !== "new" && (
          <>
            <Button
              type="button"
              variant="outline"
              disabled={stale || save.isPending}
              onClick={() => {
                if (window.confirm("Clear all positions and balances in this snapshot?"))
                  save.mutate({ action: "clear", data });
              }}
            >
              Clear snapshot
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={stale || save.isPending}
              onClick={() => {
                if (window.confirm("Delete this observed snapshot?"))
                  save.mutate({ action: "delete", data });
              }}
            >
              Delete snapshot
            </Button>
          </>
        )}
        {stale && (
          <Button type="button" variant="outline" onClick={reload}>
            Reload saved snapshot
          </Button>
        )}
      </div>
      <RequestError error={save.error || assets.error} />
      {save.isSuccess && <p role="status">Snapshot updated. Rebuild to publish the changes.</p>}
    </form>
  );
}

export function Holdings() {
  const { isBalanceHidden } = useBalancePrivacy();
  const client = useQueryClient();
  const { snapshot, status } = usePortfolioSnapshot();
  const accounts = useLedgerAccounts(false);
  const choices = accounts.data?.pages.flatMap((page) => page.items) ?? [];
  const [params, setParams] = useSearchParams();
  const selected = params.get("account") ?? "";
  const setSelected = (id: string) =>
    setParams((current) => {
      if (id) current.set("account", id);
      else current.delete("account");
      return current;
    });
  const selectedAccount = useLedgerAccount(selected);
  const account = selectedAccount.isSuccess && !selectedAccount.data.isArchived
    ? selectedAccount.data
    : undefined;
  const options = includeSelectedAccount(choices, account);
  const accountUnavailable = isAccountUnavailable(selectedAccount.error) || selectedAccount.data?.isArchived;
  const data = snapshot.data;
  const published = data?.accounts.find((item) => item.accountId === account?.id);
  const rebuild = usePortfolioRebuild();
  const policyKey = ["portfolio", "policy", account?.id];
  const isInvestment =
    account?.accountType === "SECURITIES" || account?.accountType === "CRYPTOCURRENCY";
  const currentPolicy = useQuery({
    queryKey: policyKey,
    queryFn: () => portfolioApi.getPolicy(account!.id),
    enabled: isInvestment && account?.trackingMode === "TRANSACTIONS",
  });
  const policy = useMutation({
    mutationFn: ({ id, method }: { id: string; method: CostBasisMethod }) =>
      portfolioApi.policy(id, method),
    onSuccess: (_, { id, method }) => {
      client.setQueryData(["portfolio", "policy", id], { costBasisMethod: method });
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
    },
  });
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="workspace-title">Holdings</h1>
        <div className="flex flex-wrap items-center gap-2">
          <PrivacyToggle />
          <Button
            disabled={rebuild.isPending || running(status.data?.state)}
            onClick={() => rebuild.mutate()}
          >
            Rebuild portfolio
          </Button>
        </div>
      </header>
      <div
        className={
          !data?.pending &&
          (!status.data || status.data.state === "idle" || status.data.state === "complete")
            ? "sr-only"
            : undefined
        }
      >
        <PortfolioStatus state={status.data?.state} pending={data?.pending} />
      </div>
      <RequestError
        error={
          snapshot.error ||
          status.error ||
          accounts.error ||
          (!accountUnavailable && selectedAccount.error) ||
          rebuild.error ||
          currentPolicy.error ||
          policy.error
        }
      />
      <section
        className="grid max-w-full gap-3 sm:grid-cols-2"
        aria-label="Account and publication"
      >
        <Field id="holding-account" label="Portfolio scope">
          <select
            id="holding-account"
            className="workspace-field"
            value={selected}
            onChange={(event) => setSelected(event.target.value)}
          >
            <option value="">All active accounts</option>
            {selected && !account && <option value={selected} disabled>{selectedAccount.isPending ? "Loading account…" : "Selected account unavailable"}</option>}
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </Field>
        {accounts.hasNextPage && (
          <Button variant="outline" onClick={() => void accounts.fetchNextPage()}>
            Load more accounts
          </Button>
        )}
        {account && isInvestment && account.trackingMode === "TRANSACTIONS" && (
          <Field id="holding-policy" label="Change cost basis method">
            <select
              id="holding-policy"
              className="workspace-field"
              value={currentPolicy.data?.costBasisMethod ?? ""}
              disabled={currentPolicy.isPending || currentPolicy.isError || policy.isPending}
              onChange={(event) => {
                const value = event.target.value;
                if (value === "FIFO" || value === "WAC" || value === "LIFO" || value === "HIFO")
                  policy.mutate({ id: account.id, method: value });
              }}
            >
              <option value="">Method unavailable</option>
              <option value="FIFO">FIFO</option>
              <option value="WAC">Moving average</option>
              <option value="LIFO">LIFO</option>
              <option value="HIFO">HIFO</option>
            </select>
          </Field>
        )}
        {data && !data.version && <p>No portfolio version has been published.</p>}
        {published && (
          <p>
            {isBalanceHidden
              ? "Balance hidden"
              : published.summary.netWorth === null
                ? "Valuation unavailable"
                : `${published.summary.netWorth} ${data?.baseCurrency}`}{" "}
            as of {data?.asOf}
          </p>
        )}
        {published?.summary.status.length ? (
          <p className="text-muted-foreground text-sm">
            {published.summary.status.map((value) => value.replaceAll("_", " ")).join(" · ")}
          </p>
        ) : null}
      </section>
      {data?.version && (!selected || published) && (
        <AllPortfolioPositions version={data.version} accountId={published?.accountId} />
      )}
      {accountUnavailable && (
        <p role="status">This active account is unavailable.</p>
      )}
      {published && data?.version && (
        <PositionPages
          key={`${published.accountId}-${data.version}`}
          account={published.accountId}
          version={data.version}
        />
      )}
      {account && !isBalanceHidden && account.trackingMode !== "HOLDINGS" && (
        <details>
          <summary className="cursor-pointer">Record a portfolio event</summary>
          <PortfolioEvents key={account.id} account={account} accounts={options} />
        </details>
      )}
      {!isBalanceHidden && account?.trackingMode === "HOLDINGS" && (
        <ObservationEditor key={account.id} account={account} />
      )}
    </div>
  );
}
