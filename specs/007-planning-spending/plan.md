# Wave 7 implementation plan

1. Compare whole-account published investment allocation against owner-entered class weights and calculate approximate buy/sell amounts.
2. Track one account-linked savings target and gross posted deposits toward an annual limit in that account's currency.
3. Summarize monthly ledger entries marked as spending, from explicitly selected cash and credit-card accounts in workspace currency. Compare spending against a monthly budget. Expose omissions when historical FX is unavailable.

## Architecture impact

Allocation uses the same immutable snapshot as the dashboard and the published position's base value. Goals read published progress. Contributions and monthly spending read a bounded date range of existing ledger rows and historical FX. They remain report queries. Settings live in one compact planning document outside valuation inputs. Reports exclude trades, deposits, transfers and card repayments from spending. Manual drafts use the existing ledger workflow. Reports leave order execution, tax rules, retirement simulation, merchant rules and categorized budgets for future needs.
