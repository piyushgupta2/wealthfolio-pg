import { workspaceApi, type AccountDetails, type Account as PythonAccount } from "../api/workspace";
import type { Account, Settings } from "@/lib/types";
import type { newAccountSchema } from "@/lib/schemas";
import type { output } from "zod";

export const logger = console;

export async function openUrlInBrowser(url: string) {
  window.open(url, "_blank", "noopener,noreferrer");
}

type FormAccount = output<typeof newAccountSchema>;
type Appearance = Pick<
  Settings,
  "font" | "theme" | "language" | "formattingRegion" | "defaultReturnMetric"
> &
  Partial<Pick<Settings, "themeId" | "gainColors" | "textSize" | "currencyFormattingRegions">>;

const key = "wealthfolio-original-python-appearance";
const defaults: Appearance = {
  theme: "system",
  font: "font-sans",
  language: "en",
  formattingRegion: "system",
  defaultReturnMetric: "twr",
};

function appearance(): Appearance {
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(key) ?? "{}") };
  } catch {
    return defaults;
  }
}

export async function getSettings(): Promise<Settings> {
  const settings = await workspaceApi.getSettings();
  return {
    ...appearance(),
    baseCurrency: settings.baseCurrency ?? "",
    timezone: settings.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone,
    onboardingCompleted: Boolean(settings.baseCurrency && settings.timezone),
    autoUpdateCheckEnabled: false,
    menuBarVisible: false,
    syncEnabled: false,
  };
}

export async function updateSettings(updates: Partial<Settings>): Promise<Settings> {
  const current = await getSettings();
  const {
    baseCurrency,
    timezone,
    theme,
    themeId,
    font,
    gainColors,
    textSize,
    language,
    formattingRegion,
    defaultReturnMetric,
    currencyFormattingRegions,
  } = { ...current, ...updates };
  if (updates.baseCurrency || updates.timezone) {
    await workspaceApi.saveSettings({ baseCurrency, timezone });
  }
  localStorage.setItem(
    key,
    JSON.stringify({
      theme,
      themeId,
      font,
      gainColors,
      textSize,
      language,
      formattingRegion,
      defaultReturnMetric,
      currencyFormattingRegions,
    }),
  );
  return getSettings();
}

function displayAccount(account: PythonAccount): Account {
  return {
    ...account,
    accountType: account.accountType as Account["accountType"],
    isDefault: false,
    isActive: true,
    createdAt: new Date(0),
    updatedAt: new Date(0),
  };
}

async function accountPages(archived: boolean): Promise<Account[]> {
  const accounts: Account[] = [];
  let cursor: string | null = null;
  do {
    const page = await workspaceApi.listAccounts(archived, cursor);
    accounts.push(...page.items.map(displayAccount));
    cursor = page.nextCursor;
  } while (cursor);
  return accounts;
}

export async function getAccounts(includeArchived = false): Promise<Account[]> {
  const active = accountPages(false);
  return includeArchived ? (await Promise.all([active, accountPages(true)])).flat() : active;
}

function details(account: FormAccount): AccountDetails {
  const { name, accountType, currency, trackingMode } = account;
  return { name, accountType, currency, trackingMode };
}

export async function createAccount(account: FormAccount): Promise<Account> {
  return displayAccount(
    await workspaceApi.createAccount({
      ...details(account),
      id: account.id ?? crypto.randomUUID(),
    }),
  );
}

export async function updateAccount(account: FormAccount): Promise<Account> {
  if (!account.id) throw new Error("Choose an account to edit.");
  const id = account.id;
  const current = (await getAccounts(true)).find((item) => item.id === id);
  if (!current) throw new Error("This account no longer exists.");
  const input = details(account);
  const changed = Object.entries(input).some(
    ([key, value]) => current[key as keyof AccountDetails] !== value,
  );
  const next = changed ? displayAccount(await workspaceApi.editAccount(id, input)) : current;
  return next.isArchived === account.isArchived
    ? next
    : displayAccount(await workspaceApi.setArchived(id, account.isArchived));
}

export const deleteAccount = workspaceApi.deleteAccount;
