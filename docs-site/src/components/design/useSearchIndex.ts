import {useCallback, useRef, useState} from 'react';
import useBaseUrl from '@docusaurus/useBaseUrl';

import type {IndexedPage} from './searchPages';

interface SearchIndex {
  pages: IndexedPage[] | null;
  failed: boolean;
  /** Loads the index the first time, and again after a failure. */
  load: () => void;
}

export function useSearchIndex(): SearchIndex {
  const url = useBaseUrl('/search-index.json');
  const loading = useRef(false);
  const [pages, setPages] = useState<IndexedPage[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    if (loading.current) {
      return;
    }
    loading.current = true;
    setFailed(false);
    fetch(url)
      .then((response) => {
        if (!response.ok) {
          throw new Error(`The search index answered ${response.status}`);
        }
        return response.json() as Promise<IndexedPage[]>;
      })
      .then(setPages)
      .catch((error: unknown) => {
        console.error(error);
        loading.current = false;
        setFailed(true);
      });
  }, [url]);

  return {pages, failed, load};
}
