import { useEffect, useState } from "react";

const MOBILE_VIEWPORT_BREAKPOINT = 768;
const COMPACT_VIEWPORT_BREAKPOINT = 1024;

// Viewport-based responsive detection. Initialize synchronously to avoid flash of wrong state.
const getInitialViewportBelow = (breakpoint: number) => {
  if (typeof window === "undefined") return false;
  return window.innerWidth < breakpoint;
};

export function useViewportBelow(breakpoint: number) {
  const [matches, setMatches] = useState<boolean>(() => getInitialViewportBelow(breakpoint));

  useEffect(() => {
    const checkViewport = () => {
      setMatches(window.innerWidth < breakpoint);
    };

    // A screen kept hidden (React <Activity>) misses resizes, such as a
    // rotation, until it is shown again and listens again: measure now.
    checkViewport();
    window.addEventListener("resize", checkViewport);
    return () => window.removeEventListener("resize", checkViewport);
  }, [breakpoint]);

  return matches;
}

export function useIsMobileViewport() {
  return useViewportBelow(MOBILE_VIEWPORT_BREAKPOINT);
}

export function useIsCompactTableViewport() {
  return useViewportBelow(COMPACT_VIEWPORT_BREAKPOINT);
}
