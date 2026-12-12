import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { planningApi } from "@/api/planning";
import { workspaceApi } from "@/api/workspace";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { RequestError } from "@/features/workspace/form-fields";
import { useLedgerAccounts } from "@/features/ledger/accounts";

import { Allocation } from "./allocation";
import { Goals } from "./goals";
import { Spending } from "./spending";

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
