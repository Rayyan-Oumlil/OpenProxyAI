import React, {useEffect, useMemo, useRef, useState} from 'react';
import {useHistory, useLocation} from '@docusaurus/router';

import {START_HERE, topicName} from '@site/src/components/blog/topics';
import {usePosts} from '@site/src/components/blog/usePosts';

import {whereIs} from './nav';
import {searchPages} from './searchPages';
import {useSearchIndex} from './useSearchIndex';

const POPULAR = ['/getting-started/quickstart', '/getting-started/authentication', '/api-reference/chat-completions', '/guides/deployment', '/core-concepts/caching'];
const MAX = 12;

interface Hit {
  href: string;
  title: string;
  where: string;
  text: React.ReactNode;
}

function marked(text: string, query: string): React.ReactNode {
  const word = query.toLowerCase().split(/\s+/).find((w) => w && text.toLowerCase().includes(w));
  if (!word) return text;
  const at = text.toLowerCase().indexOf(word);
  return (
    <>
      {text.slice(0, at)}
      <mark>{text.slice(at, at + word.length)}</mark>
      {text.slice(at + word.length)}
    </>
  );
}

/** The search window: over the blog on blog pages, over the docs elsewhere. Indexes: src/plugins/searchIndex.mjs. */
export default function Search({onClose}: {onClose: () => void}): React.JSX.Element {
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const history = useHistory();
  const blog = useLocation().pathname.startsWith('/blog');
  const posts = usePosts();
  const {pages, failed, load} = useSearchIndex(blog ? '/blog-search.json' : '/search-index.json');
  const label = blog ? 'Search every post' : 'Search the docs';
  const things = blog ? 'post' : 'page';

  useEffect(() => {
    load();
    input.current?.focus();
  }, [load]);

  const hits: Hit[] = useMemo(() => {
    const whereOf = (href: string) => {
      const path = href.split('#')[0];
      if (!blog) return whereIs(path)?.tab.name ?? '';
      const post = posts.find((item) => item.permalink === path);
      return post ? topicName(post.topic) : '';
    };
    if (!query.trim()) {
      if (blog) {
        return START_HERE.flatMap(([slug]) => {
          const post = posts.find((item) => item.slug === slug);
          return post ? [{href: post.permalink, title: post.title, where: topicName(post.topic), text: post.description}] : [];
        });
      }
      return POPULAR.flatMap((href) => {
        const found = whereIs(href);
        return found ? [{href, title: found.page.label, where: found.tab.name, text: found.group}] : [];
      });
    }
    return searchPages(pages ?? [], query)
      .slice(0, MAX)
      .map((result) => ({
        href: result.href,
        title: result.heading ? `${result.title}: ${result.heading}` : result.title,
        where: whereOf(result.href),
        text: marked(result.excerpt, query),
      }));
  }, [blog, posts, pages, query]);

  function status(): string {
    if (!query.trim()) return blog ? 'Good first reads' : 'Most read';
    if (failed) return 'Search could not load. Check your connection and type again.';
    if (!pages) return 'Searching…';
    if (hits.length === 0) return `No ${things} has these words. Try a shorter search.`;
    return `${hits.length} ${hits.length === 1 ? things : `${things}s`}`;
  }

  function follow(href: string): void {
    onClose();
    history.push(href);
  }

  function onKeyDown(event: React.KeyboardEvent): void {
    if (event.key === 'Escape') {
      onClose();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setSelected(Math.max(0, Math.min(hits.length - 1, selected + (event.key === 'ArrowDown' ? 1 : -1))));
    } else if (event.key === 'Enter' && event.target === input.current && hits[selected]) {
      follow(hits[selected].href);
    }
  }

  return (
    <div className="ov" onClick={(event) => event.target === event.currentTarget && onClose()} onKeyDown={onKeyDown}>
      <div className="sp" role="dialog" aria-modal="true" aria-label={label}>
        <div className="si">
          <input
            ref={input}
            type="text"
            aria-label={label}
            placeholder={label}
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setSelected(0);
            }}
          />
          <button type="button" className="ic" aria-label="Close search" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="so">
          <p role="status">{status()}</p>
          {hits.map((hit, i) => (
            <a
              key={hit.href}
              className={i === selected ? 'on' : ''}
              href={hit.href}
              onClick={(event) => {
                event.preventDefault();
                follow(hit.href);
              }}>
              <b>
                <span>{hit.title}</span>
                <i>{hit.where}</i>
              </b>
              <span>{hit.text}</span>
            </a>
          ))}
        </div>
      </div>
    </div>
  );
}
