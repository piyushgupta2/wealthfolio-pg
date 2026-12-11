import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { useSearchParams } from "react-router-dom";
import { activityEconomics, ledgerApi } from "@/api/ledger";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useRef, useState } from "react";
import { Field, RequestError } from "./form-fields";
import { useLedgerAccounts } from "./ledger-accounts";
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
  const [fileError, setFileError] = useState("");
  const fileVersion = useRef(0);
  const account = selected ? choices.find((item) => item.id === selected) : choices[0];
  const preview = useMutation({
    mutationFn: ({ accountId, csv }: { accountId: string; csv: string }) =>
      ledgerApi.preview(accountId, csv),
  });
  const save = useMutation({
    mutationFn: ({ accountId, csv, digest }: { accountId: string; csv: string; digest: string }) =>
      ledgerApi.confirm(accountId, csv, digest),
    onSuccess: () => client.invalidateQueries({ queryKey: ["ledger"] }),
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
      }
    } catch {
      if (version === fileVersion.current) setFileError("Choose a readable UTF-8 CSV file.");
    }
  }
  const canConfirm = account && preview.data?.rows.every((row) => !row.error);
  return (
    <div className="grid gap-5">
      <h1 className="workspace-title">Import activities</h1>
      <section className="workspace-panel grid gap-4" aria-label="CSV upload">
        <p className="text-muted-foreground text-sm">
          Use the built-in activity CSV format. Import up to 50 rows at a time. Include source IDs
          when importing overlapping files.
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
              {!choices.length && <option value="">No active accounts available</option>}
              {choices.map((item) => (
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
        <RequestError error={accounts.error || preview.error || save.error} />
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
      {preview.data && (
        <section className="workspace-panel grid gap-4" aria-label="Import preview">
          <h2 className="text-lg font-semibold">Preview</h2>
          <ul className="divide-border divide-y">
            {preview.data.rows.map(({ row, error, activity }) => (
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
              if (account && preview.data)
                save.mutate({ accountId: account.id, csv: content, digest: preview.data.digest });
            }}
          >
            {save.isError ? "Retry import" : "Confirm import"}
          </Button>
          {save.data && (
            <p role="status">
              {save.data.committed} committed, {save.data.skipped} already handled.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
