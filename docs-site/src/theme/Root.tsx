import React, {useCallback, useEffect, useState} from 'react';
import {useLocation} from '@docusaurus/router';

import Search from '@site/src/components/design/Search';
import {SearchContext} from '@site/src/components/design/SearchContext';

/** Holds the search window, which the header and the home page both open. `od` carries the design's colours. */
export default function Root({children}: {children: React.ReactNode}): React.JSX.Element {
  // `bg` turns on the blog's styles (blog.css), archive and tag pages included.
  const blog = useLocation().pathname.startsWith('/blog');
  const [searching, setSearching] = useState(false);
  const open = useCallback(() => setSearching(true), []);
  const close = useCallback(() => setSearching(false), []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && event.target.closest('input, textarea, [contenteditable]');
      if ((event.key.toLowerCase() === 'k' && (event.metaKey || event.ctrlKey)) || (event.key === '/' && !typing)) {
        event.preventDefault();
        open();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open]);

  return (
    <SearchContext.Provider value={open}>
      <div className={blog ? 'od bg' : 'od'}>
        {children}
        {searching && <Search onClose={close} />}
      </div>
    </SearchContext.Provider>
  );
}
