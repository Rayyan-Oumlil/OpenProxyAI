import React from 'react';
import clsx from 'clsx';
import {PageMetadata, HtmlClassNameProvider, ThemeClassNames} from '@docusaurus/theme-common';
import Layout from '@theme/Layout';
import SearchMetadata from '@theme/SearchMetadata';
import type {Props} from '@theme/BlogTagsPostsPage';

import PostCard from '@site/src/components/blog/PostCard';
import {usePosts} from '@site/src/components/blog/usePosts';

export default function BlogTagsPostsPage({tag, items}: Props): React.JSX.Element {
  const tagged = new Set(items.map((item) => item.content.metadata.permalink));
  const posts = usePosts().filter((post) => tagged.has(post.permalink));
  return (
    <HtmlClassNameProvider className={clsx(ThemeClassNames.wrapper.blogPages, ThemeClassNames.page.blogTagPostListPage)}>
      <PageMetadata title={`${tag.label} posts`} description={tag.description} />
      <SearchMetadata tag="blog_tags_posts" />
      <Layout>
        <main className="bh">
          <div className="bt">
            <h1>{tag.label} posts</h1>
          </div>
          <div className="gd">
            {posts.map((post) => (
              <PostCard key={post.slug} card={post} />
            ))}
          </div>
        </main>
      </Layout>
    </HtmlClassNameProvider>
  );
}
