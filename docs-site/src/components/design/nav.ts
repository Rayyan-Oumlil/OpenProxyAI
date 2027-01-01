import tree from '@site/src/data/nav.json';

export interface NavPage {
  doc: string;
  label: string;
}

export interface NavTab {
  id: string;
  name: string;
  groups: {name: string; pages: NavPage[]}[];
}

export const NAV: readonly NavTab[] = tree;

export const hrefOf = (doc: string): string => `/${doc}`;

const WHERE = new Map(
  NAV.flatMap((tab) => tab.groups.flatMap((group) => group.pages.map((page) => [hrefOf(page.doc), {tab, group: group.name, page}] as const))),
);

/** Where a documentation page sits, by its address. */
export const whereIs = (pathname: string) => WHERE.get(pathname.replace(/\/$/, ''));
