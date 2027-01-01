import React from 'react';
import clsx from 'clsx';
import Link from '@docusaurus/Link';
import {HtmlClassNameProvider, ThemeClassNames} from '@docusaurus/theme-common';
import {BlogPostProvider, useBlogPost} from '@docusaurus/plugin-content-blog/client';
import Layout from '@theme/Layout';
import MDXContent from '@theme/MDXContent';
import ContentVisibility from '@theme/ContentVisibility';
import BlogPostPageMetadata from '@theme/BlogPostPage/Metadata';
import BlogPostPageStructuredData from '@theme/BlogPostPage/StructuredData';
import type {Props} from '@theme/BlogPostPage';

import PostCard, {Cover} from '@site/src/components/blog/PostCard';
import {formatDay, topicName} from '@site/src/components/blog/topics';
import {usePosts} from '@site/src/components/blog/usePosts';
import {useActiveHeading} from '@site/src/components/design/useActiveHeading';
import {useCopy} from '@site/src/components/design/useCopy';

const NEXT = 4;

function Post({children}: {children: React.ReactNode}): React.JSX.Element {
  const {metadata, toc} = useBlogPost();
  const posts = usePosts();
  const post = posts.find((item) => item.permalink === metadata.permalink);
  const headings = toc.filter((heading) => heading.level === 2);
  const active = useActiveHeading(headings.map((heading) => heading.id));
  const {label, copy} = useCopy('Copy link');
  // Posts this one links to come first, then others on the same topic.
  const near = post
    ? [...new Set([...post.linked, ...posts.filter((item) => item.topic === post.topic).map((item) => item.slug)])]
        .flatMap((slug) => posts.find((item) => item.slug === slug && item.slug !== post.slug) ?? [])
        .slice(0, NEXT)
    : [];
  const links = (marked: boolean) =>
    headings.map((heading) => <a key={heading.id} className={marked && heading.id === active ? 'on' : ''} href={`#${heading.id}`} dangerouslySetInnerHTML={{__html: heading.value}} />);

  return (
    <main>
      <div className={`hb k-${post?.topic ?? 'start'}`}>
        <div>
          <div className="bx1">
            <Link className="bk" to="/blog">
              ← All posts
            </Link>
            <h1>{metadata.title}</h1>
            <p className="ds">{metadata.description}</p>
            <div className="mt2">
              {post && (
                <Link to={`/blog?topic=${post.topic}`}>
                  <b>{topicName(post.topic)}</b>
                </Link>
              )}
              {metadata.authors.map((author) => (
                <span key={author.key ?? author.name}>
                  By <a href={author.url} rel="author">{author.name}</a>
                </span>
              ))}
              <span>{formatDay(metadata.date)}</span>
              {post && <span>{post.minutes} min read</span>}
            </div>
          </div>
          {post && <Cover card={post} live />}
        </div>
      </div>
      <div className="po">
        <div className="bd">
          <nav className="toc" aria-label="In this post">
            {headings.length > 1 && (
              <>
                <b>In this post</b>
                {links(true)}
              </>
            )}
            <button type="button" className="cp" onClick={() => copy(window.location.href.split('#')[0])}>
              {label}
            </button>
          </nav>
          <article>
            <ContentVisibility metadata={metadata} />
            {headings.length > 1 && (
              <details className="mo">
                <summary>In this post</summary>
                {links(false)}
              </details>
            )}
            <div className="sc">
              <div className="l theme-doc-markdown markdown">
                <MDXContent>{children}</MDXContent>
              </div>
            </div>
            <aside className="ty">
              <div>
                <b>See it on your own machine</b>
                <p>One Docker command. No provider key needed.</p>
              </div>
              <div>
                <Link className="ou" to="/getting-started/quickstart">
                  Quickstart
                </Link>
                <a className="dm" href="https://admin-console-ecru.vercel.app/demo">
                  Live demo
                </a>
              </div>
            </aside>
          </article>
        </div>
        {near.length > 0 && (
          <section className="rn">
            <h2>Read next</h2>
            <div className="gd">
              {near.map((item) => (
                <PostCard key={item.slug} card={item} />
              ))}
            </div>
          </section>
        )}
      </div>
    </main>
  );
}

export default function BlogPostPage({content: Content}: Props): React.JSX.Element {
  return (
    <BlogPostProvider content={Content} isBlogPostPage>
      <HtmlClassNameProvider className={clsx(ThemeClassNames.wrapper.blogPages, ThemeClassNames.page.blogPostPage)}>
        <BlogPostPageMetadata />
        <BlogPostPageStructuredData />
        <Layout>
          <Post>
            <Content />
          </Post>
        </Layout>
      </HtmlClassNameProvider>
    </BlogPostProvider>
  );
}
