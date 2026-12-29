import React, {useMemo, useRef, useState} from 'react';
import Link from '@docusaurus/Link';

import SearchIcon from '@site/src/components/SearchIcon';
import {useFocusShortcut} from '@site/src/hooks/useFocusShortcut';
import {searchPages} from './search';
import {useSearchIndex} from './useSearchIndex';
import styles from './styles.module.css';

interface SidebarSearchProps {
  /** The normal sidebar menu, shown whenever the box is empty. */
  children: React.ReactNode;
  /** Called when a result is followed, so the phone menu can close. */
  onFollow?: () => void;
}

/** Searches the text of every documentation page. The index is built with the site: see src/plugins/searchIndex.mjs. */
export default function SidebarSearch({children, onFollow}: SidebarSearchProps): React.JSX.Element {
  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  const {pages, failed, load} = useSearchIndex();
  useFocusShortcut(inputRef);

  const searching = query.trim() !== '';
  const results = useMemo(() => searchPages(pages ?? [], query), [pages, query]);

  function status(): string {
    if (failed) {
      return 'Search could not load. Check your connection and type again.';
    }
    if (!pages) {
      return 'Searching…';
    }
    if (results.length === 0) {
      return 'Nothing found. Try another word.';
    }
    return `${results.length} ${results.length === 1 ? 'page' : 'pages'}`;
  }

  return (
    <>
      <div className={styles.box}>
        <label className={styles.field}>
          <SearchIcon className={styles.icon} />
          <span className={styles.srOnly}>Search the documentation</span>
          <input
            ref={inputRef}
            type="search"
            className={styles.input}
            placeholder="Search the docs…"
            value={query}
            onFocus={load}
            onChange={(event) => {
              load();
              setQuery(event.target.value);
            }}
            onKeyDown={(event) => {
              if (event.key === 'Escape') {
                setQuery('');
              }
            }}
            autoComplete="off"
            spellCheck={false}
          />
          <kbd className={styles.kbd} aria-hidden="true">
            Ctrl K
          </kbd>
        </label>
      </div>
      {searching ? (
        <nav className={`menu thin-scrollbar ${styles.results}`} aria-label="Search results">
          <p className={styles.count} role="status">
            {status()}
          </p>
          <ul className="menu__list">
            {results.map((result) => (
              <li key={result.href} className="menu__list-item">
                <Link
                  className={`menu__link ${styles.result}`}
                  to={result.href}
                  onClick={() => {
                    setQuery('');
                    onFollow?.();
                  }}
                >
                  <span className={styles.title}>{result.title}</span>
                  {result.heading && <span className={styles.heading}>{result.heading}</span>}
                  <span className={styles.excerpt}>{result.excerpt}</span>
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      ) : (
        children
      )}
    </>
  );
}
