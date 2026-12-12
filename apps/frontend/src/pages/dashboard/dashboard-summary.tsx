import { planningApi } from "@/api/planning";
import type { PortfolioSnapshot } from "@/api/portfolio";
import { DashboardCard } from "@/components/dashboard-card";
import { sumAmounts } from "@/lib/monetary-value";
import { RequestError } from "@/features/workspace/form-fields";
import { useQuery } from "@tanstack/react-query";
import { AmountDisplay, Icons, useNumberFormatting } from "@wealthfolio/ui";
import { Link } from "react-router-dom";

type Account = PortfolioSnapshot["accounts"][number];

const accountGroups = [
  { type: "SECURITIES", label: "Brokerage" },
  { type: "CASH", label: "Cash and savings" },
  { type: "CRYPTOCURRENCY", label: "Crypto" },
  { type: "CREDIT_CARD", label: "Credit cards" },
  { type: "other", label: "Other accounts" },
];

interface DashboardAccountsProps {
  accounts: Account[];
  currency: string;
  hidden: boolean;
  values?: Record<string, string | null>;
}

export function DashboardAccounts({ accounts, currency, hidden, values }: DashboardAccountsProps) {
  const groups = new Map<string, Account[]>();
  for (const account of accounts) {
    const type = accountGroups.find((group) => group.type === account.accountType)?.type ?? "other";
    const group = groups.get(type);
    if (group) group.push(account);
    else groups.set(type, [account]);
  }

  return (
    <section aria-labelledby="dashboard-accounts" className="min-w-0">
      <h2 id="dashboard-accounts" className="mb-2 text-sm font-semibold">
        Accounts
      </h2>
      <div className="grid gap-2">
        {accounts.length === 0 && (
          <p className="text-muted-foreground text-sm">No published accounts.</p>
        )}
        {accountGroups.map(({ type, label }) => {
          const members = groups.get(type);
          if (!members) return null;
          const total = sumAmounts(
            members.map(({ accountId, summary }) =>
              (values ? values[accountId] : summary.netWorth) == null
                ? null
                : Number(values ? values[accountId] : summary.netWorth),
            ),
          );

          return (
            <details key={type} className="group bg-card rounded-xl border">
              <summary className="focus-visible:ring-ring flex cursor-pointer list-none items-center gap-3 rounded-xl px-3 py-2.5 text-sm focus-visible:ring-2 focus-visible:outline-none [&::-webkit-details-marker]:hidden">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{label}</span>
                  <span className="text-muted-foreground block text-xs">
                    {members.length} {members.length === 1 ? "account" : "accounts"}
                  </span>
                </span>
                <AmountDisplay
                  value={total}
                  currency={currency}
                  isHidden={hidden}
                  className="font-semibold"
                />
                <Icons.ChevronDown
                  aria-hidden
                  className="text-muted-foreground size-4 shrink-0 transition-transform group-open:rotate-180"
                />
              </summary>
              <ul className="divide-border divide-y border-t px-3">
                {members.map((account) => (
                  <li
                    key={account.accountId}
                    className="flex items-baseline justify-between gap-3 py-2 text-sm"
                  >
                    <Link
                      to={`/accounts/${encodeURIComponent(account.accountId)}`}
                      className="min-w-0 break-words hover:underline"
                    >
                      {account.name}
                    </Link>
                    <AmountDisplay
                      value={
                        (values ? values[account.accountId] : account.summary.netWorth) == null
                          ? null
                          : Number(values ? values[account.accountId] : account.summary.netWorth)
                      }
                      currency={currency}
                      isHidden={hidden}
                    />
                  </li>
                ))}
              </ul>
            </details>
          );
        })}
      </div>
    </section>
  );
}

export function DashboardSavingsGoal({
  snapshot,
  hidden,
}: {
  snapshot?: PortfolioSnapshot;
  hidden: boolean;
}) {
  const planning = useQuery({ queryKey: ["planning", "settings"], queryFn: planningApi.settings });
  const numbers = useNumberFormatting();
  const goal = planning.data?.goal;
  const account = snapshot?.accounts.find((entry) => entry.accountId === goal?.accountId);
  const current = goal?.currency === snapshot?.baseCurrency ? account?.summary.netWorth : null;
  const target = Number(goal?.target);
  const ratio = current != null && target > 0 ? Number(current) / target : null;

  return (
    <DashboardCard
      title="Savings goal"
      action={
        <Link
          className="text-muted-foreground hover:text-foreground text-xs underline-offset-4 hover:underline"
          to="/goals"
        >
          View goals
        </Link>
      }
    >
      <RequestError error={planning.error} />
      {planning.isPending && <p className="text-muted-foreground text-sm">Loading savings goal…</p>}
      {planning.isSuccess && !goal && (
        <p className="text-muted-foreground text-sm">No savings goal yet.</p>
      )}
      {goal && (
        <div className="grid gap-2">
          <div className="flex items-baseline justify-between gap-3">
            <p className="min-w-0 text-sm font-medium break-words">{goal.name}</p>
            {!hidden && ratio != null && (
              <span className="shrink-0 text-sm font-medium">
                {numbers.formatPercent(ratio, { digits: 0 })}
              </span>
            )}
          </div>
          {!hidden && ratio != null && (
            <progress
              aria-label={`${goal.name} progress`}
              max={100}
              value={Math.max(0, Math.min(100, ratio * 100))}
              className="bg-muted [&::-moz-progress-bar]:bg-investments [&::-webkit-progress-bar]:bg-muted [&::-webkit-progress-value]:bg-investments block h-2 w-full appearance-none overflow-hidden rounded-full [&::-webkit-progress-value]:rounded-full"
            />
          )}
          <div className="text-muted-foreground flex flex-wrap items-baseline gap-x-1 text-xs">
            {hidden || current != null ? (
              <>
                <AmountDisplay
                  value={current == null ? null : Number(current)}
                  currency={goal.currency}
                  isHidden={hidden}
                />
                <span>of</span>
                <AmountDisplay value={target} currency={goal.currency} isHidden={hidden} />
              </>
            ) : (
              <span>Progress unavailable in the published portfolio.</span>
            )}
          </div>
        </div>
      )}
    </DashboardCard>
  );
}
