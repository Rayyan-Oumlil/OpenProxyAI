import fs from 'node:fs/promises';
import path from 'node:path';

const ENTITIES = {'&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#x27;': "'", '&#39;': "'"};

const textOf = (html) =>
  html
    .replace(/<a [^>]*hash-link[^>]*>.*?<\/a>/gs, '')
    .replace(/<(script|style|svg|button)\b.*?<\/\1>/gs, ' ')
    .replace(/<\/?(code|strong|em|a|span)\b[^>]*>/g, '')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&(amp|lt|gt|quot|#x27|#39);/g, (entity) => ENTITIES[entity])
    .replace(/[\u200b\s]+/g, ' ')
    .trim();

/** The sections of a built page: what comes before the first heading, then one per h2 or h3. */
export function sectionsOf(html) {
  const article = html.match(/<div class="theme-doc-markdown markdown">(.*?)<\/article>/s)?.[1] ?? '';
  const body = article.split(/<footer\b/)[0];
  const title = textOf(body.match(/<h1\b[^>]*>(.*?)<\/h1>/s)?.[1] ?? '');
  const parts = body.replace(/<h1\b.*?<\/h1>/s, '').split(/(?=<h[23]\b)/);
  const sections = parts.map((part) => {
    const heading = part.match(/^<h[23]\b[^>]*?\bid="?([^\s">]+)[^>]*>(.*?)<\/h[23]>/s);
    return {
      id: heading?.[1] ?? '',
      heading: heading ? textOf(heading[2]) : '',
      text: textOf(heading ? part.slice(heading[0].length) : part),
    };
  });
  return {title, sections: sections.filter((section) => section.heading || section.text)};
}

/** Writes search-index.json from the built documentation pages. The browser loads it on the first search. */
export default function searchIndex() {
  return {
    name: 'search-index',
    async postBuild({outDir, plugins}) {
      const docs = plugins.find((plugin) => plugin.name === 'docusaurus-plugin-content-docs');
      const permalinks = docs.content.loadedVersions.flatMap((version) => version.docs.map((doc) => doc.permalink));
      const pages = await Promise.all(
        permalinks.map(async (url) => ({
          url,
          ...sectionsOf(await fs.readFile(path.join(outDir, url, 'index.html'), 'utf8')),
        })),
      );
      const empty = pages.filter((page) => !page.title || page.sections.length === 0);
      if (empty.length > 0) {
        throw new Error(`The search index has no text for: ${empty.map((page) => page.url).join(', ')}`);
      }
      await fs.writeFile(path.join(outDir, 'search-index.json'), JSON.stringify(pages));
    },
  };
}
