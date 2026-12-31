import { Link, useLocation } from "react-router-dom";

import { useModules } from "../platform/useModules";
import { isAvailable, productForPath, visibleProducts } from "./nav";

/** The first menu: one entry per module. The sidebar beside it lists that module's pages. */
export function ModuleRail() {
  const { pathname } = useLocation();
  const { has } = useModules();
  const current = productForPath(pathname).key;

  return (
    <nav className="modules" aria-label="Modules">
      <span className="modules__mark" aria-hidden="true">
        O<span>AI</span>
      </span>
      <ul>
        {visibleProducts().map(({ key, name, short, icon: Icon, home }) => {
          const locked = !isAvailable(key, has);
          return (
            <li key={key} className={key === "settings" ? "modules__last" : undefined}>
              <Link
                to={home}
                className="modules__item"
                aria-current={key === current ? "true" : undefined}
                data-locked={locked || undefined}
                title={locked ? `${name} (not in your plan)` : name}
              >
                <Icon size={18} aria-hidden="true" />
                <span>{short}</span>
                {locked ? <span className="sr-only"> (locked)</span> : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
