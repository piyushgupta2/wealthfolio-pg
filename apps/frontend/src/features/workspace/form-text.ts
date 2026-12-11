export function formText(values: FormData, key: string) {
  const value = values.get(key);
  return typeof value === "string" ? value.trim() : "";
}
