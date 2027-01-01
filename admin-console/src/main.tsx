import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { ConfirmProvider } from "./components/ui/ConfirmDialog";
import { startDemoFromAddress } from "./demo/mode";
import { ACCESS_KEY, AuthProvider } from "./state/AuthContext";
import { ThemeProvider } from "./state/ThemeContext";
import "./styles/tokens.css";
import "./styles.css";
import "./styles/components.css";
import "./styles/screens.css";

startDemoFromAddress(ACCESS_KEY);

// Our hosted console only: a self-hosted build has no VERCEL_ENV, so it ships without this and calls nobody.
if (import.meta.env.VERCEL_ENV === "production") {
  void import("./lib/webAnalytics").then(({ startWebAnalytics }) => startWebAnalytics());
}

const queryClient = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ThemeProvider>
          <AuthProvider>
            <ConfirmProvider>
              <App />
            </ConfirmProvider>
          </AuthProvider>
        </ThemeProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>
);
