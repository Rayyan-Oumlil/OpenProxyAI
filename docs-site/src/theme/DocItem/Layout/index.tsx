import React from 'react';
import Link from '@docusaurus/Link';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import type {Props} from '@theme/DocItem/Layout';
import MDXContent from '@theme/MDXContent';

import {useActiveHeading} from '@site/src/components/design/useActiveHeading';
import {NAV, whereIs} from '@site/src/components/design/nav';
import NavGroups from '@site/src/components/design/NavGroups';
import {useCopy} from '@site/src/components/design/useCopy';

export default function DocItemLayout({children}: Props): React.JSX.Element {
  const {metadata, toc} = useDoc();
  const here = whereIs(metadata.permalink);
  const tab = here?.tab ?? NAV[0];
  const api = tab.id === 'api';
  const solo = tab.id === 'changelog';
  const rail = !api && !solo && toc.length > 1;
  const active = useActiveHeading(toc.map((heading) => heading.id));
  const {label, copy} = useCopy('Copy page');
  const article = React.useRef<HTMLDivElement>(null);

  const links = (className?: (level: number, id: string) => string) =>
    toc.map((heading) => <a key={heading.id} className={className?.(heading.level, heading.id)} href={`#${heading.id}`} dangerouslySetInnerHTML={{__html: heading.value}} />);

  return (
    <div className={solo ? 'pg solo' : 'pg'}>
      <nav className="sd" aria-label="Pages">
        <NavGroups tab={tab} current={metadata.permalink} headings={api ? toc.filter((heading) => heading.level === 2) : undefined} active={active} />
      </nav>
      <main className={api ? 'mn api' : rail ? 'mn doc' : 'mn'}>
        <article>
          <div className="cr">
            <span>{here && here.group !== here.page.label ? here.group : ''}</span>
            <button type="button" className="cp" onClick={() => copy(article.current?.innerText ?? '')}>
              {label}
            </button>
          </div>
          {toc.length > 1 && (
            <details className="mo">
              <summary>On this page</summary>
              {links()}
            </details>
          )}
          <div ref={article} className="theme-doc-markdown markdown">
            <MDXContent>{children}</MDXContent>
          </div>
        </article>
        {rail && (
          <aside className="toc">
            <b>On this page</b>
            {links((level, id) => [level === 3 ? 'd3' : '', id === active ? 'on' : ''].join(' ').trim())}
          </aside>
        )}
        <div className="after">
          <nav className="pn" aria-label="Previous and next">
            {metadata.previous && (
              <Link to={metadata.previous.permalink}>
                <span>Previous</span>
                <span>{metadata.previous.title}</span>
              </Link>
            )}
            {metadata.next && (
              <Link className="nx" to={metadata.next.permalink}>
                <span>Next</span>
                <span>{metadata.next.title}</span>
              </Link>
            )}
          </nav>
          {metadata.editUrl && (
            <p className="ed">
              <a href={metadata.editUrl}>Edit this page on GitHub</a>
            </p>
          )}
        </div>
      </main>
    </div>
  );
}
