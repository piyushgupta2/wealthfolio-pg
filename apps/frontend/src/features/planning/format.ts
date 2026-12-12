export function amount(value: string | null | undefined, currency: string) {
  if (value == null) return "Unavailable";
  return `${new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(Number(value))} ${currency}`;
}

export function workspacePeriod(timezone: string | null | undefined) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: timezone || "UTC", year: "numeric", month: "2-digit" }).formatToParts(new Date());
  const year = parts.find((part) => part.type === "year")?.value ?? "";
  const month = parts.find((part) => part.type === "month")?.value ?? "";
  return { year, month: `${year}-${month}` };
}
