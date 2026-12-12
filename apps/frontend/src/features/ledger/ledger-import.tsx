import { portfolioKeys } from "@/features/portfolio/queries";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { Link, useSearchParams } from "react-router-dom";
import { activityEconomics, ledgerApi } from "@/api/ledger";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useRef, useState } from "react";
import { Field, RequestError } from "@/features/workspace/form-fields";
import { includeSelectedAccount, isAccountUnavailable, useLedgerAccount, useLedgerAccounts } from "./accounts";
import sampleCsv from "@/assets/sample-import.csv?url";

export function LedgerImport() {
  const { isBalanceHidden } = useBalancePrivacy();
  if (isBalanceHidden)
    return (
      <div className="grid gap-3">
        <h1 className="workspace-title">Import activities</h1>
        <p>Financial details are hidden while privacy mode is on.</p>
        <PrivacyToggle />
      </div>
    );
  return <LedgerImportContent />;
}

function LedgerImportContent() {
  const accounts = useLedgerAccounts(false);
  const client = useQueryClient();
  const choices = accounts.data?.pages.flatMap((page) => page.items) ?? [];
  const [params, setParams] = useSearchParams();
  const selected = params.get("account") ?? "";
  const setSelected = (id: string) =>
    setParams((current) => {
      current.set("account", id);
      return current;
    });
  const [content, setContent] = useState("");
  const [filename, setFilename] = useState("");
  const [issuesOnly, setIssuesOnly] = useState(false);
  const [fileError, setFileError] = useState("");
  const fileVersion = useRef(0);
  const selectedAccount = useLedgerAccount(selected);
  const active = selectedAccount.isSuccess && !selectedAccount.data.isArchived
    ? selectedAccount.data
    : undefined;
  const options = includeSelectedAccount(choices, active);
  const account = selected ? active : choices[0];
  const accountError = isAccountUnavailable(selectedAccount.error) ? null : selectedAccount.error;
  const preview = useMutation({
    mutationFn: ({ accountId, csv }: { accountId: string; csv: string }) =>
      ledgerApi.preview(accountId, csv),
  });
  const save = useMutation({
    mutationFn: ({ accountId, csv, digest }: { accountId: string; csv: string; digest: string }) =>
      ledgerApi.confirm(accountId, csv, digest),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["ledger"] });
      void client.invalidateQueries({ queryKey: portfolioKeys.snapshot });
      void client.invalidateQueries({ queryKey: portfolioKeys.status });
    },
  });
  const pending = preview.isPending || save.isPending;
  const clear = () => {
    preview.reset();
    save.reset();
  };
  async function loadFile(file?: File) {
    const version = ++fileVersion.current;
    clear();
    setContent("");
    setFilename("");
    setFileError("");
    if (!file) return;
    if (file.size > 64 * 1024) {
      setFileError("Use the local CLI for CSV files larger than 64 KiB.");
      return;
    }
    try {
      const bytes = await file.arrayBuffer();
      if (version === fileVersion.current) {
        setContent(new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes));
        setFilename(file.name);
      }
    } catch {
      if (version === fileVersion.current) setFileError("Choose a readable UTF-8 CSV file.");
    }
  }
  const review = account && preview.variables?.accountId === account.id && preview.variables.csv === content
    ? preview.data
    : undefined;
  const blocked = review?.rows.filter((row) => row.error) ?? [];
  const eligible = (review?.rows.length ?? 0) - blocked.length;
  const groupedIssues = new Map<string, number[]>();
  for (const row of blocked) groupedIssues.set(row.error!, [...(groupedIssues.get(row.error!) ?? []), row.row]);
  const canConfirm = Boolean(review?.rows.length && blocked.length === 0);
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3"><h1 className="workspace-title">Import activities</h1><PrivacyToggle /></header>
      <p className="text-muted-foreground text-sm" aria-label="Import stages">1. Upload · 2. Review and confirm</p>
      <section className="workspace-panel grid gap-4" aria-label="CSV upload">
        <p className="text-muted-foreground text-sm">
          Upload a UTF-8 CSV up to 64 KiB and 50 rows. Include a source system and source record ID
          for each entry when importing overlapping files; together they prevent duplicate entries.
        </p>
        <a
          className="justify-self-start text-sm underline"
          href={sampleCsv}
          download="wealthfolio-activity-example.csv"
        >
          Download the built-in example
        </a>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="import-account" label="Target account">
            <select
              id="import-account"
              className="workspace-field"
              value={account?.id ?? ""}
              disabled={pending}
              onChange={(event) => {
                setSelected(event.target.value);
                clear();
              }}
            >
              {!account && <option value="" disabled>{selected ? (selectedAccount.isPending ? "Loading account…" : "Selected active account unavailable") : "No active accounts available"}</option>}
              {options.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field id="import-file" label="Activity CSV" error={fileError}>
            <Input
              id="import-file"
              type="file"
              accept=".csv,text/csv"
              disabled={pending}
              onChange={(event) => void loadFile(event.target.files?.[0])}
            />
          </Field>
          {accounts.hasNextPage && (
            <Button variant="outline" onClick={() => void accounts.fetchNextPage()}>
              Load more accounts
            </Button>
          )}
        </div>
        <RequestError error={accounts.error || accountError || preview.error || save.error} />
        <Button
          className="justify-self-start"
          disabled={!account || !content || pending}
          onClick={() => {
            if (account) {
              save.reset();
              preview.mutate({ accountId: account.id, csv: content });
            }
          }}
        >
          Preview CSV
        </Button>
      </section>
      {account && review && (
        <section className="workspace-panel grid gap-4" aria-label="Import preview">
          <div><h2 className="text-lg font-semibold">Review</h2>
            <p className="text-muted-foreground text-sm">{account?.name} · {filename} · {eligible} eligible · {blocked.length} blocked</p>
          </div>
          {blocked.length > 0 && <div role="alert" className="grid gap-2 text-sm"><p>Correct the CSV and upload it again before confirming.</p><ul className="list-inside list-disc">{[...groupedIssues].map(([error, lines]) => <li key={error}>Rows {lines.join(", ")}: {error}</li>)}</ul></div>}
          <div role="group" aria-label="Preview rows" className="flex gap-2"><Button variant={!issuesOnly ? "secondary" : "ghost"} size="sm" aria-pressed={!issuesOnly} onClick={() => setIssuesOnly(false)}>All rows</Button><Button variant={issuesOnly ? "secondary" : "ghost"} size="sm" aria-pressed={issuesOnly} onClick={() => setIssuesOnly(true)}>Issues only</Button></div>
          <ul className="divide-border divide-y">
            {review.rows.filter((row) => !issuesOnly || row.error).map(({ row, error, activity }) => (
              <li key={row} className="py-2 text-sm">
                <span className="font-medium">Row {row}</span>{" "}
                {error ? (
                  <span className="text-destructive">{error}</span>
                ) : (
                  <span>
                    {activity?.activityDate} · {activity?.activityType}
                    {activity?.assetSymbol ? ` · ${activity.assetSymbol}` : ""} ·{" "}
                    {activity && activityEconomics(activity)}
                    {activity?.fee ? ` · Fee ${activity.fee}` : ""}
                    {activity?.tax ? ` · Tax ${activity.tax}` : ""}
                  </span>
                )}
              </li>
            ))}
          </ul>
          <Button
            disabled={!canConfirm || pending || save.isSuccess}
            className="justify-self-start"
            onClick={() => {
              save.mutate({ accountId: account.id, csv: content, digest: review.digest });
            }}
          >
            {save.isError ? "Retry import" : "Confirm import"}
          </Button>
          {save.data && (
            <div role="status" className="grid gap-2 text-sm"><p>{save.data.committed} committed, {save.data.skipped} already handled. Portfolio valuations update after a rebuild.</p><Link className="w-fit underline" to={`/activities?account=${encodeURIComponent(account.id)}`}>View account activities</Link></div>
          )}
        </section>
      )}
    </div>
  );
}
