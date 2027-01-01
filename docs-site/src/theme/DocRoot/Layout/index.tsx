import React from 'react';
import type {Props} from '@theme/DocRoot/Layout';

/** DocItem/Layout draws the sidebar too: it needs the page's headings, which only it has. */
export default function DocRootLayout({children}: Props): React.JSX.Element {
  return <>{children}</>;
}
