import React from 'react';
import Link from '@docusaurus/Link';

import {hrefOf, type NavTab} from './nav';

export interface Heading {
  id: string;
  value: string;
  level: number;
}

interface Props {
  tab: NavTab;
  current: string;
  /** Headings listed under the current page (API pages have no "On this page" rail). */
  headings?: readonly Heading[];
  active?: string;
  onFollow?: () => void;
}

export default function NavGroups({tab, current, headings, active, onFollow}: Props): React.JSX.Element {
  return (
    <>
      {tab.groups.map((group) => (
        <section key={group.name}>
          <b>{group.name}</b>
          {group.pages.map((page) => {
            const on = hrefOf(page.doc) === current.replace(/\/$/, '');
            return (
              <React.Fragment key={page.doc}>
                <Link className={on ? 'on' : ''} aria-current={on ? 'page' : undefined} to={hrefOf(page.doc)} onClick={onFollow}>
                  {page.label}
                </Link>
                {on && headings && headings.length > 0 && (
                  <div className="in">
                    {headings.map((heading) => (
                      <a key={heading.id} className={heading.id === active ? 'on' : ''} href={`#${heading.id}`} onClick={onFollow} dangerouslySetInnerHTML={{__html: heading.value}} />
                    ))}
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </section>
      ))}
    </>
  );
}
