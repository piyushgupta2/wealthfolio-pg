import { WorkspaceError } from "@/api/workspace";
import { worldCurrencies } from "@wealthfolio/ui/lib/currencies";
import type { ComponentProps, ReactNode } from "react";

export function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="grid content-start gap-2 text-sm font-medium">
      <label htmlFor={id}>{label}</label>
      {children}
      {error && (
        <span id={`${id}-error`} role="alert" className="text-destructive text-sm font-normal">
          {error}
        </span>
      )}
    </div>
  );
}

export function CurrencySelect(props: ComponentProps<"select">) {
  return (
    <select className="workspace-field" {...props}>
      <option value="">Choose a currency</option>
      {worldCurrencies.map(({ value, label }) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </select>
  );
}

export function RequestError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div role="alert" className="border-destructive/30 rounded-lg border px-4 py-3 text-sm">
      <p>{error instanceof WorkspaceError ? error.message : "The request failed. Try again."}</p>
      {error instanceof WorkspaceError && error.status === 401 && (
        <a href="/" target="_blank" rel="noopener" className="underline">
          Sign in in a new tab
        </a>
      )}
    </div>
  );
}
