export const accountTypeLabels = {
  SECURITIES: "Investment",
  CASH: "Cash",
  CREDIT_CARD: "Credit card",
  CRYPTOCURRENCY: "Cryptocurrency",
} as const;

export const trackingModeLabels = {
  NOT_SET: "Not set",
  TRANSACTIONS: "Transactions",
  HOLDINGS: "Holdings",
} as const;

export interface AccountDetails {
  name: string;
  accountType: keyof typeof accountTypeLabels;
  currency: string;
  trackingMode: keyof typeof trackingModeLabels;
}

export interface CreateAccount extends AccountDetails {
  id: string;
}

export interface Account extends CreateAccount {
  isArchived: boolean;
}

interface AccountPage {
  items: Account[];
  nextCursor: string | null;
}

export interface WorkspaceSettings {
  baseCurrency: string | null;
  timezone: string | null;
}

export class WorkspaceError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: Record<string, string> = {},
  ) {
    super(message);
  }

  get uncertain() {
    return this.status === 0 || this.status === 503;
  }
}

export async function request<T>(
  path: string,
  method: "GET" | "POST" | "PUT" | "DELETE" = "GET",
  body?: object,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
      redirect: "manual",
      signal: AbortSignal.timeout(20_000),
    });
  } catch {
    throw new WorkspaceError("The workspace could not be reached. Try again.", 0);
  }
  if (response.type === "opaqueredirect" || response.status === 401) {
    throw new WorkspaceError("Your session has expired. Sign in again, then retry here.", 401);
  }
  if (response.status === 204) return undefined as T;
  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data: unknown = isJson ? await response.json().catch(() => null) : null;
  if (response.ok && typeof data === "object" && data !== null) return data as T;
  const error = typeof data === "object" && data !== null ? (data as Record<string, unknown>) : {};
  const fields = error.fieldErrors;
  const fieldErrors =
    typeof fields === "object" && fields !== null
      ? Object.fromEntries(
          Object.entries(fields as Record<string, unknown>).filter(
            (entry): entry is [string, string] => typeof entry[1] === "string",
          ),
        )
      : {};
  throw new WorkspaceError(
    typeof error.message === "string"
      ? error.message
      : "The workspace could not complete the request. Try again.",
    response.ok ? 0 : response.status,
    fieldErrors,
  );
}

export const workspaceApi = {
  listAccounts(archived: boolean, cursor: string | null) {
    const params = new URLSearchParams({ archived: String(archived) });
    if (cursor) params.set("cursor", cursor);
    return request<AccountPage>(`/accounts?${params}`);
  },
  getAccount: (id: string) => request<Account>(`/accounts/${encodeURIComponent(id)}`),
  createAccount: (data: CreateAccount) => request<Account>("/accounts", "POST", data),
  editAccount: (id: string, data: AccountDetails) =>
    request<Account>(`/accounts/${id}`, "PUT", data),
  setArchived: (id: string, isArchived: boolean) =>
    request<Account>(`/accounts/${id}/archive`, "PUT", { isArchived }),
  deleteAccount: (id: string) => request<void>(`/accounts/${id}?confirmed=true`, "DELETE"),
  getSettings: () => request<WorkspaceSettings>("/settings"),
  saveSettings: (data: NonNullableSettings) => request<WorkspaceSettings>("/settings", "PUT", data),
};

interface NonNullableSettings {
  baseCurrency: string;
  timezone: string;
}
