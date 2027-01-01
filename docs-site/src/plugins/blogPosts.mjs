/** Every post's card, and what to read after it, for the blog's pages. */
const TOPICS = ['start', 'models', 'costs', 'security', 'agents', 'rules', 'compare'];

export default function blogPosts() {
  return {
    name: 'blog-posts',
    async allContentLoaded({allContent, actions}) {
      const {blogPosts: posts} = allContent['docusaurus-plugin-content-blog'].default;
      const wrong = posts.filter(({metadata}) => !TOPICS.includes(metadata.frontMatter.topic) || !metadata.frontMatter.cover);
      if (wrong.length > 0) {
        throw new Error(`These posts need a \`cover\` and a \`topic\` (${TOPICS.join(', ')}): ${wrong.map((post) => post.metadata.source).join(', ')}`);
      }
      const cards = posts.map(({metadata, content}) => ({
        slug: metadata.permalink.split('/').at(-1),
        permalink: metadata.permalink,
        title: metadata.title,
        description: metadata.description,
        date: new Date(metadata.date).toISOString(),
        minutes: Math.max(1, Math.ceil(metadata.readingTime ?? 1)),
        topic: metadata.frontMatter.topic,
        cover: metadata.frontMatter.cover,
        linked: [...content.matchAll(/\]\(\/blog\/([a-z0-9-]+)/g)].map((match) => match[1]),
      }));
      actions.setGlobalData({posts: cards});
    },
  };
}
