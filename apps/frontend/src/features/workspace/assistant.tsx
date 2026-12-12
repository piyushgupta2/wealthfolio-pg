import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { PrivacyToggle } from "@/components/privacy-toggle";
import { assistantApi, type AssistantTopic } from "@/api/assistant";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Field, RequestError } from "./form-fields";
import { usePortfolioSnapshot } from "@/features/portfolio/publication";

const labels: Record<string, string> = {
  as_of: "Published date",
  currency: "Currency",
  account_value: "Account value",
  standalone_value: "Assets less loans",
  net_worth: "Net worth",
};

export function Assistant() {
  const { isBalanceHidden } = useBalancePrivacy();
  if (isBalanceHidden)
    return (
      <div className="grid gap-3">
        <h1 className="workspace-title">Portfolio assistant</h1>
        <p>Financial details are hidden while privacy mode is on.</p>
        <PrivacyToggle />
      </div>
    );
  return <AssistantContent />;
}

function AssistantContent() {
  const [topic, setTopic] = useState<AssistantTopic>("net_worth");
  const { snapshot } = usePortfolioSnapshot();
  const client = useQueryClient();
  const version = snapshot.data?.version;
  const preview = useQuery({
    queryKey: ["assistant", topic, version],
    queryFn: () => assistantApi.preview(topic),
    enabled: Boolean(version),
    staleTime: 0,
  });
  const currentPreview = preview.data?.version === version ? preview.data : undefined;
  useEffect(() => {
    if (preview.data && version && preview.data.version !== version)
      void client.invalidateQueries({ queryKey: ["portfolio", "snapshot"] });
  }, [client, preview.data, version]);
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3"><h1 className="workspace-title">Portfolio assistant</h1><PrivacyToggle /></header>
      <Field id="assistant-topic" label="Question">
        <select
          id="assistant-topic"
          className="workspace-field w-fit"
          value={topic}
          onChange={(event) =>
            setTopic(event.target.value === "account_value" ? "account_value" : "net_worth")
          }
        >
          <option value="net_worth">What was my published net worth?</option>
          <option value="account_value">What were my accounts worth?</option>
        </select>
      </Field>
      <RequestError error={snapshot.error || preview.error} />
      {snapshot.isPending && <p role="status">Loading publication…</p>}
      {snapshot.isSuccess && !version && <p>Publish a portfolio on Overview to ask a question.</p>}
      {version && (preview.isPending || (preview.data && !currentPreview)) && <p role="status">Loading portfolio summary.</p>}
      {currentPreview && <Explanation key={currentPreview.fingerprint} preview={currentPreview} />}
    </div>
  );
}

function Explanation({ preview }: { preview: Awaited<ReturnType<typeof assistantApi.preview>> }) {
  const explain = useMutation({ mutationFn: assistantApi.explain });
  return (
    <section className="workspace-panel grid gap-4" aria-label="Portfolio summary">
      <h2 className="font-semibold">Local answer</h2>
      <p>{preview.localAnswer}</p>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        {Object.entries(preview.facts).map(([name, value]) => (
          <div key={name} className="flex items-center justify-between gap-2 sm:pe-6">
            <dt>{labels[name] ?? name}</dt>
            <dd>{value ?? "Unavailable"}</dd>
          </div>
        ))}
      </dl>
      {preview.model && (
        <>
          <p>
            Send “{preview.topic === "net_worth" ? "What was my published net worth?" : "What were my accounts worth?"}” and the facts shown above to Gemini ({preview.model}) for an explanation.
          </p>
          <Button
            type="button"
            className="w-fit"
            disabled={explain.isPending}
            onClick={() => explain.mutate(preview)}
          >
            Send to Gemini
          </Button>
        </>
      )}
      {!preview.model && <p className="text-muted-foreground text-sm">External explanation is not configured. The local answer is available above.</p>}
      <RequestError error={explain.error} />
      {explain.isPending && <p role="status">Waiting for Gemini.</p>}
      {explain.data && (
        <p role="status" className="whitespace-pre-wrap">
          {explain.data.text}
        </p>
      )}
    </section>
  );
}
