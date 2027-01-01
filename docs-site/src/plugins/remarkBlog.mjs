import fs from 'node:fs';

/** Blog posts: pictures sit in their own frame, and a post's mermaid diagrams use the drawn versions. */
const DIAGRAMS = JSON.parse(fs.readFileSync(new URL('../data/blog-diagrams.json', import.meta.url), 'utf8'));

const figure = (image) => ({
  type: 'mdxJsxFlowElement',
  name: 'figure',
  attributes: [{type: 'mdxJsxAttribute', name: 'className', value: 'fg'}],
  children: [image],
});

export default function remarkBlog() {
  return (tree, file) => {
    const slug = file.data.frontMatter?.slug ?? String(file.path ?? '').replaceAll('\\', '/').match(/\/blog\/\d{4}-\d\d-\d\d-(.+)\.mdx?$/)?.[1];
    if (!slug) return;
    const drawn = DIAGRAMS[slug] ?? [];
    let used = 0;
    tree.children = tree.children.map((node) => {
      if (node.type === 'code' && node.lang === 'mermaid' && drawn[used]) {
        const {src, alt} = drawn[used++];
        return figure({type: 'image', url: src, alt});
      }
      const only = node.type === 'paragraph' && node.children.length === 1 ? node.children[0] : null;
      return only?.type === 'image' ? figure(only) : node;
    });
  };
}
