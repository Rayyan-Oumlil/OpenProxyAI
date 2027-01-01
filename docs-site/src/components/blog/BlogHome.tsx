import React, {useEffect, useState} from 'react';
import Link from '@docusaurus/Link';
import {useHistory, useLocation} from '@docusaurus/router';

import {useOpenSearch} from '@site/src/components/design/SearchContext';
import PostCard, {Cover, Meta} from './PostCard';
import {START_HERE, TOPICS} from './topics';
import {usePosts} from './usePosts';

const FIRST = 15;
const STEP = 14;

export default function BlogHome(): React.JSX.Element {
  const posts = usePosts();
  const openSearch = useOpenSearch();
  const history = useHistory();
  const {search} = useLocation();
  const [topic, setTopic] = useState('all');
  const [show, setShow] = useState(FIRST);

  // The address carries the topic, so the menu and a post's topic can link to it.
  useEffect(() => {
    const wanted = new URLSearchParams(search).get('topic');
    setTopic(TOPICS.find(([id]) => id === wanted)?.[0] ?? 'all');
    setShow(wanted ? STEP : FIRST);
  }, [search]);

  const all = topic === 'all';
  const [top] = posts;
  const list = all ? posts.slice(1) : posts.filter((post) => post.topic === topic);
  // Two cards in every fourteen are wide, which keeps the four-column grid full.
  const wide = (i: number) => (all || i > 0) && [4, 13].includes((i + (all ? 13 : 0)) % 14);

  return (
    <main className="bh">
      <div className="bt">
        <h1>Running AI at work, explained</h1>
        <button type="button" className="bs" onClick={openSearch}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
            <circle cx="11" cy="11" r="6.5" />
            <path d="M16 16l4.5 4.5" />
          </svg>
          <span>Search every post</span>
        </button>
      </div>
      <div className="tp" id="posts">
        <div>
          {TOPICS.map(([id, name]) => (
            <button key={id} type="button" className={id === topic ? 'on' : ''} aria-pressed={id === topic} onClick={() => history.replace(id === 'all' ? '/blog' : `/blog?topic=${id}`)}>
              <i className={`k-${id}`} />
              <span>{name}</span>
              <em>{id === 'all' ? posts.length : posts.filter((post) => post.topic === id).length}</em>
            </button>
          ))}
        </div>
      </div>
      <div className="gd">
        {all && top && (
          <>
            <Link className={`pc big k-${top.topic}`} to={top.permalink}>
              <div className="tx">
                <Meta card={top} />
                <h2>{top.title}</h2>
                <p>{top.description}</p>
              </div>
              <Cover card={top} live />
            </Link>
            <section className="nw">
              <h2>New here? Start with these</h2>
              <ol>
                {START_HERE.map(([slug, short], i) => {
                  const post = posts.find((item) => item.slug === slug);
                  return (
                    post && (
                      <li key={slug}>
                        <Link to={post.permalink}>
                          <i>{i + 1}</i>
                          <b>{short}</b>
                          <span>{post.minutes} min read</span>
                        </Link>
                      </li>
                    )
                  );
                })}
              </ol>
            </section>
          </>
        )}
        {/* Every post is in the page, so each one can be found; the rest are only hidden. */}
        {list.map((post, i) => (
          <PostCard key={post.slug} card={post} wide={wide(i)} hidden={i >= show} />
        ))}
      </div>
      {list.length > show && (
        <div className="mr">
          <button type="button" onClick={() => setShow(show + STEP)}>
            Show more posts
          </button>
        </div>
      )}
    </main>
  );
}
