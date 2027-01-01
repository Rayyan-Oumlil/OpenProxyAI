import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

import nav from './src/data/nav.json';

// The order of "Previous" and "Next". The header and sidebar are drawn from the same file.
const sidebars: SidebarsConfig = Object.fromEntries(
  nav.map((tab) => [`${tab.id}Sidebar`, tab.groups.flatMap((group) => group.pages.map((page) => page.doc))]),
);

export default sidebars;
