import React, { Suspense } from "react";
import { createRoot } from "react-dom/client";
import { StartupBoundary } from "@/components/startup-boundary";
import { StartupScreen } from "@/components/startup-screen";
import { ExternalLinkProvider } from "@wealthfolio/ui/components/ui/external-link";
import { openUrlInBrowser } from "@/adapters";
import App from "./App";
import "./globals.css";
import "./features/workspace/workspace.css";
import "./i18n/i18n";

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <StartupBoundary>
      <Suspense fallback={<StartupScreen />}>
        <ExternalLinkProvider openUrl={openUrlInBrowser}>
          <App />
        </ExternalLinkProvider>
      </Suspense>
    </StartupBoundary>
  </React.StrictMode>,
);
