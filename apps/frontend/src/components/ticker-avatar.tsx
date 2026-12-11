import fallbackLogo from "@/assets/asset-logo-fallback.svg";
import { useBalancePrivacy } from "@/hooks/use-balance-privacy";
import { cn } from "@/lib/utils";
import { useState } from "react";

interface TickerAvatarProps {
  logoUrl?: string | null;
  className?: string;
}

export function TickerAvatar({ logoUrl, className = "size-8" }: TickerAvatarProps) {
  const { isBalanceHidden } = useBalancePrivacy();
  const [failedUrl, setFailedUrl] = useState<string>();
  const activeUrl = !isBalanceHidden && logoUrl !== failedUrl ? logoUrl : null;
  return (
    <img
      src={activeUrl ?? fallbackLogo}
      className={cn("rounded-full object-cover", className)}
      alt=""
      loading="lazy"
      decoding="async"
      crossOrigin={activeUrl ? "anonymous" : undefined}
      referrerPolicy="no-referrer"
      data-logo-source={activeUrl ? "yahoo-finance" : "fallback"}
      onError={activeUrl ? () => setFailedUrl(activeUrl) : undefined}
    />
  );
}
