import * as Dialog from "@radix-ui/react-dialog";
import { LogOut, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";

import { ThemeToggle } from "../../components/ui/ThemeToggle";
import { cn } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";
import { productForPath } from "./nav";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapsed?: () => void;
  onClose?: () => void;
}

const initials = (name: string): string =>
  name
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");

function UserBlock({ collapsed }: { collapsed: boolean }) {
  const { user, logout } = useAuth();
  const identity = user?.name ?? user?.email ?? "Unknown user";
  return (
    <div className="rail__foot">
      <div className="rail__user">
        {collapsed ? null : (
          <>
            <span className="avatar" aria-hidden="true">
              {initials(identity)}
            </span>
            <div className="whoami">
              <p className="whoami__name" title={identity}>
                {identity}
              </p>
              <p className="whoami__role">{user?.role ?? "member"}</p>
            </div>
          </>
        )}
        <button type="button" className="icon-btn" onClick={logout} title="Sign out" aria-label="Sign out">
          <LogOut size={16} aria-hidden="true" />
        </button>
      </div>
      <ThemeToggle compact={collapsed} />
    </div>
  );
}

/** The pages of the module you are in. */
export function Sidebar({ collapsed, onToggleCollapsed, onClose }: SidebarProps) {
  const { pathname } = useLocation();
  const product = productForPath(pathname);
  // A product with one section is already named by the title.
  const sectioned = product.groups.length > 1;

  return (
    <div className="sidebar">
      <div className="rail__head">
        {collapsed ? null : <p className="sidebar__title">{product.name}</p>}
        {onToggleCollapsed ? (
          <button
            type="button"
            className="icon-btn"
            onClick={onToggleCollapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar (Ctrl+B)" : "Collapse sidebar (Ctrl+B)"}
          >
            {collapsed ? <PanelLeftOpen size={16} aria-hidden="true" /> : <PanelLeftClose size={16} aria-hidden="true" />}
          </button>
        ) : null}
        {onClose ? (
          <Dialog.Close className="icon-btn" aria-label="Close navigation">
            <X size={16} aria-hidden="true" />
          </Dialog.Close>
        ) : null}
      </div>

      <nav className="rail__nav" aria-label="Main">
        {product.groups.map((group) => (
          <section key={group.id} aria-labelledby={`nav-${group.id}`}>
            <h2 id={`nav-${group.id}`} className={cn("nav-group", (collapsed || !sectioned) && "sr-only")}>
              {group.label}
            </h2>
            <ul>
              {group.items
                .filter((item) => !item.hidden)
                .map(({ label, to, icon: Icon }) => (
                  <li key={to}>
                    <NavLink to={to} end={to === "/"} className="nav-item" title={collapsed ? label : undefined}>
                      <Icon size={16} aria-hidden="true" />
                      <span className={cn(collapsed && "sr-only")}>{label}</span>
                    </NavLink>
                  </li>
                ))}
            </ul>
          </section>
        ))}
      </nav>

      <UserBlock collapsed={collapsed} />
    </div>
  );
}
