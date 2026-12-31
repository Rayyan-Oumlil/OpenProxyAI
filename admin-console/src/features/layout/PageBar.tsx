import { Search } from "lucide-react";
import { Fragment, useMemo, type ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Crumb } from "./breadcrumbs";

interface PageBarProps {
  crumbs: Crumb[];
  onOpenSearch: () => void;
  /** Before everything else: the wordmark. */
  leading?: ReactNode;
  /** Status shown after the search button. */
  trailing?: ReactNode;
}

/** The way to jump elsewhere (the palette), and the trail back from a page the sidebar does not list. */
export function PageBar({ crumbs, onOpenSearch, leading, trailing }: PageBarProps) {
  const shortcut = useMemo(() => (/Mac|iPhone|iPad/i.test(navigator.userAgent) ? "⌘K" : "Ctrl K"), []);
  return (
    <div className="pagebar">
      {leading}
      <button type="button" className="btn-outline pagebar__search" onClick={onOpenSearch} aria-keyshortcuts="Control+K Meta+K">
        <Search size={14} aria-hidden="true" />
        <span className="pagebar__search-text">Search pages and modules</span>
        <kbd className="pagebar__kbd">
          {shortcut}
        </kbd>
      </button>
      {trailing}
      {crumbs.length > 0 ? (
        <nav aria-label="Breadcrumb" className="pagebar__crumbs">
          <ol className="crumbs">
            {crumbs.map((crumb, index) => {
              const last = index === crumbs.length - 1;
              return (
                <Fragment key={`${crumb.label}-${index}`}>
                  <li className="crumbs__item" aria-current={last ? "page" : undefined}>
                    {crumb.to && !last ? <Link to={crumb.to}>{crumb.label}</Link> : crumb.label}
                  </li>
                  {last ? null : (
                    <li className="crumbs__sep" aria-hidden="true">
                      /
                    </li>
                  )}
                </Fragment>
              );
            })}
          </ol>
        </nav>
      ) : null}
    </div>
  );
}
