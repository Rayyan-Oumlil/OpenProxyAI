export interface IndexedSection {
  id: string;
  heading: string;
  text: string;
}

export interface IndexedPage {
  url: string;
  title: string;
  sections: IndexedSection[];
}

export interface Result {
  href: string;
  title: string;
  heading: string;
  excerpt: string;
}

const MAX_RESULTS = 20;
const EXCERPT = 90;
const IN_TITLE = 100;
const IN_HEADING = 10;

const count = (text: string, words: string[]): number =>
  words.filter((word) => text.toLowerCase().includes(word)).length;

function excerptOf(text: string, words: string[]): string {
  const lower = text.toLowerCase();
  const found = words.map((word) => lower.indexOf(word)).filter((at) => at >= 0);
  const start = Math.max(0, Math.min(...found, text.length) - 30);
  const from = start === 0 || found.length === 0 ? 0 : text.indexOf(' ', start) + 1;
  const cut = text.slice(from, from + EXCERPT).trim();
  return `${from > 0 ? '…' : ''}${cut}${from + EXCERPT < text.length ? '…' : ''}`;
}

/** Pages whose text holds every word, best first. Each one links to its section that fits best. */
export function searchPages(pages: readonly IndexedPage[], query: string): Result[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) {
    return [];
  }
  return pages
    .flatMap((page) => {
      const inTitle = count(page.title, words);
      const sections = page.sections
        .map((section) => ({
          section,
          found: count(`${page.title} ${section.heading} ${section.text}`, words),
          score: count(section.heading, words) * IN_HEADING + count(section.text, words),
        }))
        .filter(({found}) => found === words.length)
        .sort((a, b) => b.score - a.score);
      const best = sections[0];
      if (!best) {
        return [];
      }
      // A page found by its title opens at its top.
      const target = inTitle === words.length ? page.sections[0] : best.section;
      return [
        {
          score: inTitle * IN_TITLE + best.score * IN_HEADING + sections.length,
          result: {
            href: target.id ? `${page.url}#${target.id}` : page.url,
            title: page.title,
            heading: target.heading,
            excerpt: excerptOf(target.text, words),
          },
        },
      ];
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, MAX_RESULTS)
    .map(({result}) => result);
}
