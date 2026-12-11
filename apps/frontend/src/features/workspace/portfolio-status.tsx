const descriptions: Record<string, string> = {
  queued: "Portfolio rebuild queued.",
  running: "Rebuilding the portfolio. The last complete values remain available.",
  complete: "Portfolio rebuild complete. Published values are available.",
  failed:
    "The portfolio rebuild failed. Previous values are still available. Select Rebuild portfolio to retry.",
  expired:
    "The portfolio rebuild timed out. Previous values are still available. Select Rebuild portfolio to retry.",
};

export function PortfolioStatus({ state, pending }: { state?: string; pending?: boolean }) {
  const description = state && descriptions[state];
  return (
    <div role="status" aria-live="polite" className="empty:hidden">
      {description && <p>{description}</p>}
      {pending && <p>New inputs are pending publication.</p>}
    </div>
  );
}
