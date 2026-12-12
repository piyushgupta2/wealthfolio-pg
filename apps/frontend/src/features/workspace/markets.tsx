import { useSearchParams } from "react-router-dom";
import { ledgerApi } from "@/api/ledger";
import { marketApi } from "@/api/market";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useEffect, useState } from "react";
import { CurrencySelect, Field, RequestError } from "./form-fields";

const utcDate = (value: Date) => value.toISOString().slice(0, 10);

export function Markets() {
  const [params] = useSearchParams();
  const [asset, setAsset] = useState(params.get("asset") ?? "");
  const [symbol, setSymbol] = useState(params.get("symbol") ?? "");
  const [lookup, setLookup] = useState(params.get("symbol") ?? "");
  const [kind, setKind] = useState(params.get("kind") === "fx" ? "fx" : "price");
  const [base, setBase] = useState(params.get("base") ?? "");
  const [quote, setQuote] = useState("");
  const [day, setDay] = useState(() => params.get("day") ?? utcDate(new Date()));
  const [start, setStart] = useState(() => utcDate(new Date(Date.now() - 30 * 86_400_000)));
  const [end, setEnd] = useState(() => utcDate(new Date()));
  const [value, setValue] = useState("");
  const [window, setWindow] = useState<{ key: string; start: string; end: string }>();
  const key =
    kind === "price"
      ? asset
        ? `price:${asset}`
        : ""
      : base && quote && base !== quote
        ? `fx:${base}-${quote}`
        : "";
  const client = useQueryClient();
  const latest = useQuery({
    queryKey: ["market", "latest"],
    queryFn: marketApi.latest,
    refetchInterval: (query) => (query.state.data?.pollAfterSeconds ?? 3600) * 1000,
  });
  const status = useQuery({
    queryKey: ["market", "status"],
    queryFn: marketApi.status,
    refetchInterval: (query) =>
      ["queued", "running"].includes(query.state.data?.state ?? "") ? 2_500 : 60_000,
  });
  const busy = ["queued", "running"].includes(status.data?.state ?? "");
  const finished = !busy && status.data?.updatedAt;
  useEffect(() => {
    if (finished) {
      void client.invalidateQueries({ queryKey: ["market", "latest"] });
      void client.invalidateQueries({ queryKey: ["market", "history"] });
    }
  }, [client, finished]);
  const assets = useQuery({
    queryKey: ["ledger-assets", lookup],
    queryFn: () => ledgerApi.assets(lookup),
  });
  const history = useQuery({
    queryKey: ["market", "history", window],
    queryFn: () =>
      window ? marketApi.history(window.key, window.start, window.end) : Promise.resolve([]),
    enabled: Boolean(window),
  });
  const refresh = useMutation({
    mutationFn: marketApi.refresh,
    onSuccess: () => client.invalidateQueries({ queryKey: ["market"] }),
  });
  const edit = useMutation({
    mutationFn: (remove: boolean) =>
      remove ? marketApi.removeOverride(key, day) : marketApi.override(key, day, value),
    onSuccess: () => client.invalidateQueries({ queryKey: ["market"] }),
  });
  const point = key ? latest.data?.points[key] : undefined;
  return (
    <div className="grid gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="workspace-title">Market data</h1>
        <Button disabled={refresh.isPending || busy} onClick={() => refresh.mutate()}>
          Refresh market data
        </Button>
      </header>
      <p className="text-muted-foreground text-sm">Refreshing stores new observations. Rebuild the portfolio to publish valuations using them; existing stored values remain available during refresh.</p>
      <p role="status" className="text-muted-foreground text-sm">
        {status.data?.state === "idle"
          ? "No refresh has run yet."
          : status.data &&
            `Refresh ${status.data.state} · ${status.data.completed} updated · ${status.data.failed} unavailable`}
      </p>
      {status.data && Object.keys(status.data.sources).length > 0 && (
        <ul className="text-muted-foreground text-sm">
          {Object.entries(status.data.sources).map(([source, count]) => (
            <li key={source}>
              {source}: {count} unavailable
            </li>
          ))}
        </ul>
      )}
      {status.data && !busy && (status.data.failed > 0 || status.data.state === "failed") && <p role="alert" className="text-destructive text-sm">Some sources could not refresh. Review the source counts and try refreshing again.</p>}
      {status.data && !busy && status.data.state !== "idle" && (
        <Button
          variant="outline"
          className="justify-self-start"
          onClick={() => void latest.refetch()}
        >
          Load latest stored prices
        </Button>
      )}
      <RequestError
        error={
          latest.error ||
          status.error ||
          refresh.error ||
          edit.error ||
          history.error ||
          assets.error
        }
      />
      <section aria-label="Market series" className="workspace-panel grid gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field id="market-kind" label="Series">
            <select
              id="market-kind"
              className="workspace-field"
              value={kind}
              onChange={(event) => setKind(event.target.value)}
            >
              <option value="price">Instrument price</option>
              <option value="fx">Exchange rate</option>
            </select>
          </Field>
          {kind === "price" ? (
            <>
              <Field id="market-search" label="Find instrument by symbol">
                <Input
                  id="market-search"
                  value={symbol}
                  onChange={(event) => setSymbol(event.target.value)}
                  onBlur={() => setLookup(symbol.trim().toUpperCase())}
                  maxLength={40}
                />
              </Field>
              <Field id="market-asset" label="Instrument">
                <select
                  id="market-asset"
                  className="workspace-field"
                  value={asset}
                  onChange={(event) => setAsset(event.target.value)}
                >
                  <option value="">Choose an instrument</option>
                  {assets.data?.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.symbol} · {item.currency}
                    </option>
                  ))}
                </select>
              </Field>
            </>
          ) : (
            <>
              <Field id="market-base" label="From currency">
                <CurrencySelect
                  id="market-base"
                  value={base}
                  onChange={(event) => setBase(event.target.value)}
                />
              </Field>
              <Field id="market-quote" label="To currency">
                <CurrencySelect
                  id="market-quote"
                  value={quote}
                  onChange={(event) => setQuote(event.target.value)}
                />
              </Field>
            </>
          )}
        </div>
        {key && <div className="grid gap-1"><h2 className="font-semibold">Latest stored observation</h2><p>{point ? `${point.value} · Effective ${point.day} · ${point.source === "manual" ? "Manual override" : point.source}` : "No stored value for this series."}</p>{point?.observedAt && <p className="text-muted-foreground text-sm">Observed {new Date(point.observedAt).toLocaleString(undefined, { timeZone: "UTC", timeZoneName: "short" })}</p>}</div>}
      </section>
      <section className="workspace-panel grid gap-4" aria-label="Market history controls">
        <div><h2 className="font-semibold">Observation history</h2><p className="text-muted-foreground text-sm">Choose a window of up to 366 days. Manual overrides take precedence for the same date.</p></div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="market-start" label="History from">
            <Input
              id="market-start"
              type="date"
              value={start}
              onChange={(event) => setStart(event.target.value)}
            />
          </Field>
          <Field id="market-end" label="History to">
            <Input
              id="market-end"
              type="date"
              value={end}
              onChange={(event) => setEnd(event.target.value)}
            />
          </Field>
        </div>
        <Button variant="outline" className="w-fit" disabled={!key || !start || !end} onClick={() => setWindow({ key, start, end })}>Load history</Button>
        {window?.key === key && history.isPending && <p role="status">Loading observations…</p>}
        {window?.key === key && history.isSuccess && (history.data.length ? <ul className="divide-border divide-y">{history.data.slice().reverse().map((item) => <li className="flex flex-wrap justify-between gap-2 py-2" key={item.day}><span>{item.day}</span><span>{item.value}</span><span className="text-muted-foreground">{item.source === "manual" ? "Manual override" : item.source}</span></li>)}</ul> : <p>No observations in this window.</p>)}
      </section>
      <section className="workspace-panel grid gap-4" aria-label="Manual override">
        <div><h2 className="font-semibold">Manual override</h2><p className="text-muted-foreground text-sm">Save a value for the selected series and date, or remove an existing override to reveal the provider value.</p></div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="market-day" label="Override date">
            <Input id="market-day" type="date" value={day} onChange={(event) => setDay(event.target.value)} />
          </Field>
          <Field id="market-value" label="Manual value">
            <Input
              id="market-value"
              inputMode="decimal"
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          </Field>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={!key || !day || !value || edit.isPending}
            onClick={() => edit.mutate(false)}
          >
            Save override
          </Button>
          <Button
            variant="outline"
            disabled={!key || !day || edit.isPending}
            onClick={() => edit.mutate(true)}
          >
            Remove override
          </Button>
        </div>
        {edit.isSuccess && <p role="status">Override updated. Rebuild the portfolio to publish the change.</p>}
      </section>
    </div>
  );
}
