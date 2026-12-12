import { Toaster } from "@/components/sonner";
import { PrivacyProvider } from "@/context/privacy-context";
import { useAccounts } from "@/hooks/use-accounts";
import { AppDirectionProvider } from "@/i18n/direction";
import { SettingsProvider, useSettingsContext } from "@/lib/settings-provider";
import { PortfolioPage } from "@/pages/dashboard/portfolio-page";
import { AppSidebar } from "@/pages/layouts/navigation/app-sidebar";
import type { NavLink, NavigationProps } from "@/pages/layouts/navigation/app-navigation";
import Accounts from "@/pages/settings/accounts/accounts-page";
import Appearance from "@/pages/settings/appearance/appearance-page";
import { LanguageRegionSettings } from "@/pages/settings/general/language-region-settings";
import { BalanceSheet, DataHealth } from "@/features/workspace/balance-sheet";
import { RequestError } from "@/features/workspace/form-fields";
import { Ledger } from "@/features/workspace/ledger";
import { Settings } from "@/features/workspace/settings";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ApplicationShell, Icons, PageScrollContainer, TooltipProvider } from "@wealthfolio/ui";
import { CircleHelp, Landmark, Upload } from "lucide-react";
import { MotionConfig } from "motion/react";
import { lazy, Suspense, type ReactNode } from "react";
import {
  BrowserRouter,
  Link,
  NavLink as RouterLink,
  Route,
  Routes,
  useParams,
} from "react-router-dom";
import { useTranslation } from "react-i18next";

const Assistant = lazy(() =>
  import("@/features/workspace/assistant").then((module) => ({ default: module.Assistant })),
);

const Insights = lazy(() =>
  import("@/features/workspace/dashboard").then((module) => ({ default: module.Dashboard })),
);

const Holdings = lazy(() =>
  import("@/features/workspace/holdings").then((module) => ({ default: module.Holdings })),
);

const LedgerImport = lazy(() =>
  import("@/features/workspace/ledger-import").then((module) => ({ default: module.LedgerImport })),
);

const Markets = lazy(() =>
  import("@/features/workspace/markets").then((module) => ({ default: module.Markets })),
);

const Planning = lazy(() =>
  import("@/features/workspace/planning").then((module) => ({ default: module.Planning })),
);

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false, staleTime: 30_000 } },
});

function Frame({ children }: { children: ReactNode }) {
  return <div className="mx-auto w-full max-w-6xl px-4 py-6 md:px-8">{children}</div>;
}

function AccountDetails() {
  const { id } = useParams();
  const { accounts, isLoading, error } = useAccounts({
    includeArchived: true,
    filterActive: false,
  });
  const account = accounts.find((row) => row.id === id);
  if (isLoading) return <p role="status">Loading account.</p>;
  if (error) return <RequestError error={error} />;
  if (!account) return <div className="grid gap-3"><p>Account unavailable.</p><Link className="underline" to="/settings/accounts">Back to accounts</Link></div>;
  return <Ledger key={id} accountId={account.id} initialArchived={account.isArchived} />;
}

function GeneralSettings() {
  const { settings } = useSettingsContext();
  return (
    <div className="grid gap-6">
      <Settings />
      {settings?.onboardingCompleted && <LanguageRegionSettings />}
    </div>
  );
}

function SettingsRoutes({ children }: { children: ReactNode }) {
  return (
    <Frame>
      <nav aria-label="Settings" className="mb-6 flex flex-wrap gap-2">
        <RouterLink to="/settings" end className="workspace-link">
          General
        </RouterLink>
        <RouterLink to="/settings/accounts" className="workspace-link">
          Accounts
        </RouterLink>
        <RouterLink to="/settings/appearance" className="workspace-link">
          Appearance
        </RouterLink>
        <RouterLink to="/settings/market-data" className="workspace-link">
          Market data
        </RouterLink>
      </nav>
      {children}
    </Frame>
  );
}

function Layout() {
  const { t } = useTranslation();
  const navigation: NavigationProps = {
    primary: [
      { icon: <Icons.Insight />, title: t("common:dashboard"), href: "/dashboard" },
      { icon: <Icons.Dashboard />, title: t("common:insights"), href: "/insights" },
      { icon: <Icons.Holdings />, title: t("common:holdings"), href: "/holdings" },
      { icon: <Icons.Activity />, title: t("common:activities"), href: "/activities" },
      { icon: <Upload />, title: "Import", href: "/import" },
      { icon: <Landmark />, title: "Balance sheet", href: "/balance-sheet" },
      { icon: <Icons.Goals />, title: "Planning", href: "/goals" },
      { icon: <Icons.Sparkles />, title: t("common:assistant"), href: "/assistant" },
      { icon: <CircleHelp />, title: "Data health", href: "/health" },
    ],
    secondary: [{ icon: <Icons.Settings />, title: t("common:settings"), href: "/settings" }],
  };
  return (
    <ApplicationShell className="app-shell h-dvh overflow-hidden">
      <a
        href="#main-content"
        className="focus:bg-background sr-only focus:not-sr-only focus:absolute focus:start-3 focus:top-3 focus:z-50 focus:rounded-md focus:p-3"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Skip to content
      </a>
      <AppSidebar navigation={navigation} />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <nav
          aria-label="Workspace"
          className="border-border flex shrink-0 items-center justify-between border-b p-1.5 text-xs md:hidden"
        >
          {navigation.primary
            .filter((link) => ["/dashboard", "/holdings", "/activities"].includes(link.href))
            .map((link) => (
              <RouterLink key={link.href} to={link.href} className="workspace-link px-2">
                {link.title}
              </RouterLink>
            ))}
          <details className="relative z-30">
            <summary className="workspace-link cursor-pointer list-none px-2">More</summary>
            <div className="bg-card border-border absolute end-0 top-full grid max-h-[55dvh] w-48 overflow-auto rounded-md border p-1 shadow-lg">
              {[
                ...navigation.primary.filter(
                  (link) => !["/dashboard", "/holdings", "/activities"].includes(link.href),
                ),
                ...(navigation.secondary ?? []),
              ].map((link: NavLink) => (
                <RouterLink
                  key={link.href}
                  to={link.href}
                  className="workspace-link"
                  onClick={(event) =>
                    event.currentTarget.closest("details")?.removeAttribute("open")
                  }
                >
                  {link.title}
                </RouterLink>
              ))}
            </div>
          </details>
        </nav>
        <PageScrollContainer
          role="main"
          id="main-content"
          aria-label="Workspace content"
          tabIndex={-1}
        >
          <Suspense
            fallback={
              <p className="p-4" role="status">
                Loading page.
              </p>
            }
          >
            <Routes>
              <Route index element={<PortfolioPage />} />
              <Route path="dashboard" element={<PortfolioPage />} />
              <Route
                path="insights"
                element={
                  <Frame>
                    <Insights />
                  </Frame>
                }
              />
              <Route
                path="activities"
                element={
                  <Frame>
                    <Ledger />
                  </Frame>
                }
              />
              <Route
                path="accounts/:id"
                element={
                  <Frame>
                    <AccountDetails />
                  </Frame>
                }
              />
              <Route
                path="accounts"
                element={
                  <SettingsRoutes>
                    <Accounts />
                  </SettingsRoutes>
                }
              />
              <Route
                path="holdings"
                element={
                  <Frame>
                    <Holdings />
                  </Frame>
                }
              />
              <Route
                path="import"
                element={
                  <Frame>
                    <LedgerImport />
                  </Frame>
                }
              />
              <Route
                path="balance-sheet"
                element={
                  <Frame>
                    <BalanceSheet />
                  </Frame>
                }
              />
              <Route
                path="health"
                element={
                  <Frame>
                    <DataHealth />
                  </Frame>
                }
              />
              <Route
                path="goals"
                element={
                  <Frame>
                    <Planning />
                  </Frame>
                }
              />
              <Route
                path="assistant"
                element={
                  <Frame>
                    <Assistant />
                  </Frame>
                }
              />
              <Route
                path="markets"
                element={
                  <Frame>
                    <Markets />
                  </Frame>
                }
              />
              <Route
                path="settings"
                element={
                  <SettingsRoutes>
                    <GeneralSettings />
                  </SettingsRoutes>
                }
              />
              <Route
                path="settings/accounts"
                element={
                  <SettingsRoutes>
                    <Accounts />
                  </SettingsRoutes>
                }
              />
              <Route
                path="settings/appearance"
                element={
                  <SettingsRoutes>
                    <Appearance />
                  </SettingsRoutes>
                }
              />
              <Route
                path="settings/market-data"
                element={
                  <SettingsRoutes>
                    <Markets />
                  </SettingsRoutes>
                }
              />
              <Route
                path="*"
                element={
                  <Frame>
                    <h1 className="workspace-title">Page unavailable</h1>
                    <Link className="underline" to="/">
                      Return to dashboard
                    </Link>
                  </Frame>
                }
              />
            </Routes>
          </Suspense>
        </PageScrollContainer>
      </div>
    </ApplicationShell>
  );
}

export default function App() {
  return (
    <AppDirectionProvider>
      <MotionConfig reducedMotion="user">
        <QueryClientProvider client={queryClient}>
          <SettingsProvider>
            <PrivacyProvider>
              <TooltipProvider>
                <BrowserRouter useTransitions={false}>
                  <Layout />
                </BrowserRouter>
                <Toaster mobileOffset={{ top: "68px" }} closeButton expand={false} />
              </TooltipProvider>
            </PrivacyProvider>
          </SettingsProvider>
        </QueryClientProvider>
      </MotionConfig>
    </AppDirectionProvider>
  );
}
