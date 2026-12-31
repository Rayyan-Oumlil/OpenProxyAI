import { itemForPath } from "./nav";

export interface Crumb {
  label: string;
  /** Absent for the current page and for the group, which has no page of its own. */
  to?: string;
}

/** Pages that live under a sidebar page and are not in the sidebar themselves. */
const SUBPAGES: Record<string, string> = {
  "/logs": "Request trace",
  "/incidents": "Incident",
  "/rules": "Rule",
  "/cases": "Case",
};

const clean = (pathname: string): string => (pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname);

/**
 * Group > page (> sub-page), from the same data as the sidebar so the two cannot disagree.
 * Unknown paths get no breadcrumbs rather than a guess.
 */
export function breadcrumbsFor(pathname: string): Crumb[] {
  const path = clean(pathname);
  const found = itemForPath(path);
  if (!found) return [];
  const { group, item } = found;

  const sub = path === item.to ? undefined : SUBPAGES[item.to];
  return sub ? [{ label: group.label }, { label: item.label, to: item.to }, { label: sub }] : [{ label: group.label }, { label: item.label }];
}

/** The top bar shows a trail only where the sidebar cannot say where you are: detail and hidden pages. */
export function isSubpage(pathname: string): boolean {
  const path = clean(pathname);
  const found = itemForPath(path);
  return Boolean(found && (found.item.hidden || path !== found.item.to));
}
