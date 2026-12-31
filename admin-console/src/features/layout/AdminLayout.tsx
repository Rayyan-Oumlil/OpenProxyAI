import { useCallback, useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Menu } from "lucide-react";
import { Suspense } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { LoadingState } from "../../components/LoadingState";
import { DemoBanner } from "../../demo/DemoBanner";
import { RouteErrorBoundary } from "../../components/RouteErrorBoundary";

import { DESKTOP_QUERY, useMediaQuery } from "../../lib/useMediaQuery";
import { breadcrumbsFor, isSubpage } from "./breadcrumbs";
import { CommandPalette } from "./CommandPalette";
import { EnforcementChip } from "./EnforcementChip";
import { ModuleRail } from "./ModuleRail";
import { moduleForPath } from "./nav";
import { PageBar } from "./PageBar";
import { Sidebar } from "./Sidebar";
import { ModuleGate } from "../platform/ModuleGate";

const COLLAPSE_KEY = "sidebarCollapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === "true";
  } catch {
    return false;
  }
}

function Wordmark() {
  return (
    <span className="wordmark">
      OpenProxy<span>AI</span>
    </span>
  );
}

export function AdminLayout() {
  const isDesktop = useMediaQuery(DESKTOP_QUERY);
  const location = useLocation();
  const [collapsed, setCollapsed] = useState<boolean>(readCollapsed);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(COLLAPSE_KEY, String(collapsed));
    } catch {
      // Preference just will not persist.
    }
  }, [collapsed]);

  // Following a link, or growing the window to desktop width, closes the drawer. Adjusting state while
  // rendering (React's documented way to reset state when an input changes) avoids an extra render pass.
  const [seen, setSeen] = useState({ path: location.pathname, isDesktop });
  if (seen.path !== location.pathname || seen.isDesktop !== isDesktop) {
    setSeen({ path: location.pathname, isDesktop });
    setDrawerOpen(false);
  }

  const onKeyDown = useCallback(
    (event: KeyboardEvent) => {
      if (isDesktop && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "b") {
        event.preventDefault();
        setCollapsed((value) => !value);
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    },
    [isDesktop],
  );

  useEffect(() => {
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onKeyDown]);

  return (
    <div className="shell" data-collapsed={isDesktop && collapsed}>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      {isDesktop ? (
        <aside className="rail" aria-label="Sidebar">
          <ModuleRail />
          <Sidebar collapsed={collapsed} onToggleCollapsed={() => setCollapsed((value) => !value)} />
        </aside>
      ) : (
        <>
          <header className="topbar">
            <button
              ref={menuButton}
              type="button"
              className="icon-btn"
              aria-label="Open navigation"
              aria-expanded={drawerOpen}
              aria-controls="nav-drawer"
              onClick={() => setDrawerOpen(true)}
            >
              <Menu size={18} aria-hidden="true" />
            </button>
            <Wordmark />
          </header>
          <Dialog.Root open={drawerOpen} onOpenChange={setDrawerOpen}>
            <Dialog.Portal>
              <Dialog.Overlay className="drawer-scrim" />
              <Dialog.Content
                id="nav-drawer"
                className="rail rail--drawer"
                aria-describedby={undefined}
                onCloseAutoFocus={(event) => {
                  // Opened by state rather than a Dialog.Trigger, so hand focus back to the menu button ourselves.
                  event.preventDefault();
                  menuButton.current?.focus();
                }}
              >
                <Dialog.Title className="sr-only">Navigation</Dialog.Title>
                <ModuleRail />
                <Sidebar collapsed={false} onClose={() => setDrawerOpen(false)} />
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        </>
      )}

      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />

      <main id="main-content" className="main" tabIndex={-1}>
        <PageBar
          crumbs={isSubpage(location.pathname) ? breadcrumbsFor(location.pathname) : []}
          onOpenSearch={() => setPaletteOpen(true)}
          leading={isDesktop ? <Wordmark /> : null}
          trailing={<EnforcementChip />}
        />
        <div className="main__body">
        <DemoBanner />
        <RouteErrorBoundary resetKey={location.pathname}>
          <Suspense fallback={<LoadingState label="Loading page…" />}>
            <ModuleGate product={moduleForPath(location.pathname)}>
              <Outlet />
            </ModuleGate>
          </Suspense>
        </RouteErrorBoundary>
        </div>
      </main>
    </div>
  );
}
