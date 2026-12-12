import { Link, useParams, useSearchParams } from "react-router-dom";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useState } from "react";
import { useAmountFormatting, useDateFormatting } from "@wealthfolio/ui";
import { Field, RequestError } from "@/features/workspace/form-fields";
import { usePortfolioSnapshot } from "@/features/portfolio/publication";

import {
  includeSelectedAccount,
  isAccountUnavailable,
  useLedgerAccount,
  useLedgerAccounts,
} from "./accounts";
import { AccountLedger } from "./account-ledger";
import { AssetEditor } from "./instrument-editor";

function LedgerHeader({ title }: { title: string }) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="workspace-title">{title}</h1>
      <PrivacyToggle />
    </header>
  );
}

export function AccountLedgerRoute() {
  const { id = "" } = useParams();
  const account = useLedgerAccount(id);
  const { snapshot } = usePortfolioSnapshot();
  const { isBalanceHidden } = useBalancePrivacy();
  const amounts = useAmountFormatting();
  const dates = useDateFormatting();

  if (account.isPending) return <p role="status">Loading account…</p>;
  if (account.isError) {
    return (
      <div className="grid gap-3">
        {isAccountUnavailable(account.error) ? (
          <p>Account unavailable.</p>
        ) : (
          <RequestError error={account.error} />
        )}
        <Link className="underline" to="/settings/accounts">
          Back to accounts
        </Link>
      </div>
    );
  }
  const { data } = account;
  const published = snapshot.data?.accounts.find((item) => item.accountId === data.id);
  const currency = snapshot.data?.baseCurrency;
  const asOf = snapshot.data?.asOf;
  const value = published?.summary.netWorth;

  return (
    <div className="grid gap-5">
      <LedgerHeader title={data.name} />
      <div className="workspace-panel flex flex-wrap items-center gap-4">
        <span>
          {data.currency} · {data.isArchived ? "Archived" : "Active"}
        </span>
        {published && currency && (
          <span>
            Published value ({currency === data.currency ? "native" : `converted to ${currency}`}){" "}
            {isBalanceHidden
              ? "Hidden"
              : value == null
                ? "Unavailable"
                : amounts.formatAmount(value, currency)}
            {asOf && ` · ${dates.formatCalendarDate(asOf)}`}
          </span>
        )}
        {!data.isArchived && (
          <Link className="underline" to={`/holdings?account=${data.id}`}>
            View account holdings
          </Link>
        )}
        <Link className="underline" to="/activities">
          All activities
        </Link>
        <Link className="underline" to="/settings/accounts">
          Back to accounts
        </Link>
      </div>
      <AccountLedger key={data.id} account={data} />
      {!data.isArchived && <AssetEditor />}
    </div>
  );
}

export function Ledger() {
  const [archivedPreference, setArchivedPreference] = useState(false);
  const [params, setParams] = useSearchParams();
  const selected = params.get("account") ?? "";
  const setSelected = (id: string) =>
    setParams((current) => {
      if (id) current.set("account", id);
      else current.delete("account");
      return current;
    });
  const selectedAccount = useLedgerAccount(selected);
  const details = selectedAccount.isSuccess ? selectedAccount.data : undefined;
  const archived = details?.isArchived ?? archivedPreference;
  const accounts = useLedgerAccounts(archived);
  const choices = accounts.data?.pages.flatMap((page) => page.items) ?? [];
  const account = selected ? details : choices[0];
  const options = includeSelectedAccount(choices, details);
  const accountUnavailable = isAccountUnavailable(selectedAccount.error);

  return (
    <div className="grid gap-5">
      <LedgerHeader title="Activities" />
      <div className="workspace-panel grid gap-4 sm:grid-cols-2">
        <Field id="account-scope" label="Account status">
          <select
            id="account-scope"
            className="workspace-field"
            value={String(archived)}
            onChange={(event) => {
              setArchivedPreference(event.target.value === "true");
              setSelected("");
            }}
          >
            <option value="false">Active accounts</option>
            <option value="true">Archived accounts</option>
          </select>
        </Field>
        <Field id="ledger-account" label="Account">
          <select
            id="ledger-account"
            className="workspace-field"
            value={account?.id ?? ""}
            onChange={(event) => setSelected(event.target.value)}
          >
            {!account && (
              <option value="" disabled>
                {selected ? "Selected account unavailable or loading" : "No accounts available"}
              </option>
            )}
            {options.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </Field>
        <RequestError error={accounts.error} />
        {accounts.hasNextPage && (
          <Button variant="outline" onClick={() => void accounts.fetchNextPage()}>
            Load more accounts
          </Button>
        )}
      </div>
      {selected && selectedAccount.isPending && <p role="status">Loading account…</p>}
      {accountUnavailable && <p>Account unavailable.</p>}
      {!accountUnavailable && <RequestError error={selectedAccount.error} />}
      {account && <AccountLedger key={account.id} account={account} />}
      {!archived && <AssetEditor />}
    </div>
  );
}
