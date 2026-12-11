import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import logo from "@/assets/logo-gold.png";

interface StartupScreenProps {
  message?: string;
  error?: string;
  children?: ReactNode;
}

/** This fallback must render even before translation resources are ready. */
export function StartupScreen({ message, error, children }: StartupScreenProps) {
  const { t } = useTranslation("common", { useSuspense: false });
  const label =
    message ??
    (error
      ? t("profiles.startupFailed", { defaultValue: "Couldn’t open Wealthfolio" })
      : t("profiles.opening", { defaultValue: "Opening Wealthfolio…" }));
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-[#100f0f] px-6 py-16 text-center text-[#fffcf0]">
      <img
        src={logo}
        alt="Wealthfolio"
        className={`size-20 object-contain ${error ? "" : "splash-logo-pulse"}`}
      />
      <div className={error ? "w-full max-w-sm space-y-2 text-center" : "contents"}>
        <p
          role="status"
          className={error ? "text-lg font-semibold text-balance break-words" : "sr-only"}
        >
          {label}
        </p>
        {error && (
          <p
            role="alert"
            className="text-muted-foreground text-sm leading-relaxed text-pretty break-words"
          >
            {error}
          </p>
        )}
      </div>
      {children && <div className="flex flex-wrap justify-center gap-3">{children}</div>}
    </main>
  );
}
