import type { Logger } from "../types";

/**
 * Logger implementation using console
 */
export const logger: Logger = {
  error: (...args: unknown[]) => console.error(...args),
  warn: (...args: unknown[]) => console.warn(...args),
  info: (...args: unknown[]) => console.warn(...args),
  debug: (...args: unknown[]) => console.warn(...args),
  trace: (...args: unknown[]) => console.warn(...args),
};

/** Legacy component calls have no matching FastAPI operation. */
export const invoke = async <T>(command: string, _payload?: Record<string, unknown>): Promise<T> => {
  throw new Error(`This command is unavailable in the Python app (${command}).`);
};
