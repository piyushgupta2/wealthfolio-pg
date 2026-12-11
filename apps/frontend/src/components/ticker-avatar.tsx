import { useState } from "react";

import { parseOccSymbol } from "@/lib/occ-symbol";
import { cn } from "@/lib/utils";
import {
  Avatar,
  AvatarFallback,
  AvatarImage,
  getCashAvatarLabel,
  getTickerLogoPaths,
} from "@wealthfolio/ui";

declare const __WEALTHFOLIO_TICKER_LOGOS__: string[];

const bundledLogos =
  typeof __WEALTHFOLIO_TICKER_LOGOS__ === "undefined"
    ? null
    : new Set(__WEALTHFOLIO_TICKER_LOGOS__);

interface TickerAvatarProps {
  symbol: string;
  exchangeMic?: string | null;
  instrumentType?: string | null;
  className?: string;
  imageClassName?: string;
}

const getFallbackAvatarLabel = (symbol: string): string => symbol.slice(0, 4);

export const TickerAvatar = ({
  symbol,
  exchangeMic,
  instrumentType,
  className = "size-8",
  imageClassName = "object-cover p-0",
}: TickerAvatarProps) => {
  // For OCC option symbols (e.g. "AAPL250321C00150000"), use the underlying ticker for logo
  const parsed = symbol ? parseOccSymbol(symbol) : null;
  const logoSymbol = parsed ? parsed.underlying : symbol;

  // Extract the base symbol (before any dot, hyphen, or colon) for fallback
  const baseSymbol = logoSymbol ? logoSymbol.split(/[.:-]/)[0].toUpperCase() : "";
  const fullSymbol = logoSymbol ? logoSymbol.toUpperCase() : "";

  const cashAvatarLabel = getCashAvatarLabel(fullSymbol);
  // Try the exact market logo before the unsuffixed logo.
  const possibleLogos = getTickerLogoPaths(fullSymbol, exchangeMic, instrumentType);
  const bundledLogoUrls = bundledLogos
    ? possibleLogos
        .filter((url) => bundledLogos.has(url))
        .map((url) => (import.meta.env.DEV ? url : `/assets${url}`))
    : possibleLogos;
  const chainKey = bundledLogoUrls.join("\n");
  const fallbackAvatarLabel = baseSymbol ? getFallbackAvatarLabel(baseSymbol) : "•";

  // Index of the candidate currently shown; restarts from 0 whenever the chain changes
  const [failed, setFailed] = useState({ chainKey, index: 0 });
  const candidateIndex = failed.chainKey === chainKey ? failed.index : 0;
  const logoUrl = bundledLogoUrls[candidateIndex] ?? "";
  const logoSource = logoUrl ? "bundled" : "initials";

  if (cashAvatarLabel) {
    return (
      <Avatar key="cash" className={cn("font-semibold", className)}>
        <AvatarFallback className="bg-primary/80 dark:bg-primary/20 text-xs font-semibold text-white">
          <span className="p-1" title={fullSymbol}>
            {cashAvatarLabel}
          </span>
        </AvatarFallback>
      </Avatar>
    );
  }

  return (
    <Avatar className={className} data-logo-source={logoSource}>
      <AvatarImage
        src={logoUrl}
        alt={fullSymbol}
        className={imageClassName}
        onLoadingStatusChange={(status) => {
          if (status === "error" && logoUrl && candidateIndex < bundledLogoUrls.length) {
            setFailed({ chainKey, index: candidateIndex + 1 });
          }
        }}
      />
      <AvatarFallback className="bg-primary/80 dark:bg-primary/20 font-medium text-white">
        <span
          className={cn(
            "px-0.5 leading-none",
            fallbackAvatarLabel.length >= 4 ? "text-2xs" : "text-xs",
          )}
          title={fullSymbol}
        >
          {fallbackAvatarLabel}
        </span>
      </AvatarFallback>
    </Avatar>
  );
};
