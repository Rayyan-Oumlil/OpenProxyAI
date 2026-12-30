import { describe, expect, it } from 'vitest';
import { render } from '../entry-server';
import { FRENCH } from './fr';
import { languageOf, translate } from './language';

const PAGES = ['', '/product', '/security', '/providers', '/compare', '/pricing', '/no-such-page'];

/** Names, code and words that are the same in both languages. */
const SAME = new Set([
  'OpenProxy', 'AI', 'OpenProxyAI', 'OpenProxyAI · Apache-2.0', 'OpenProxyAI logo', 'Docs', 'GitHub', 'Français', 'Finance', 'Questions', 'Secrets', 'Administration',
  'Anthropic', 'Google', 'Mistral', 'Cohere', 'Groq', 'Messages', 'Okta', 'Microsoft Entra ID', 'OpenTelemetry', 'HashiCorp Vault', 'AWS Secrets Manager',
  'terminal', 'Copy terminal', 'python',
]);
const isCode = (text: string): boolean => /^(docker compose|git clone|client = OpenAI|[-+] +base_url)/.test(text);

/** Every text and spoken label of a page, in order. */
function texts(html: string): string[] {
  const decode = (s: string) => s.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  const visible = html.replace(/<style[\s\S]*?<\/style>/g, '').replace(/<!-- -->/g, '\u0000');
  const labels = [...visible.matchAll(/ (?:aria-label|alt|placeholder|title)="([^"]*)"/g)].map(m => m[1]);
  return [...visible.replace(/<[^>]*>/g, '\u0000').split('\u0000'), ...labels].map(s => decode(s).trim()).filter(s => /\p{L}{2}/u.test(s));
}

describe('the French website', () => {
  it.each(PAGES)('has no English left on %s', page => {
    const english = new Set(texts(render(page || '/')));
    const left = texts(render(`/fr${page}`)).filter(text => english.has(text) && !SAME.has(text) && !isCode(text));
    expect([...new Set(left)]).toEqual([]);
  });

  it('has a French text for everything shown only after a click', () => {
    const sources = Object.values(import.meta.glob<string>('../{components,sections,pages}/*.tsx', { query: '?raw', import: 'default', eager: true }));
    const marked = sources.flatMap(source => [...source.matchAll(/\bt\('((?:[^'\\]|\\.)*)'\)/g)].map(m => m[1].replace(/\\'/g, "'").trim()));
    expect([...new Set(marked)].filter(text => !Object.hasOwn(FRENCH, text) && !SAME.has(text))).toEqual([]);
  });

  it('keeps French links inside the French site', () => {
    expect(render('/fr')).toContain('href="/fr/pricing"');
    expect(render('/fr')).not.toContain('href="/pricing"');
  });

  it('reads the language from the address and keeps the spaces around a text', () => {
    expect([languageOf('/'), languageOf('/fr'), languageOf('/fr/pricing'), languageOf('/fruit')]).toEqual(['en', 'fr', 'fr', 'en']);
    expect(translate('fr', ' Pricing ')).toBe(' Tarifs ');
    expect(translate('fr', 'constructor')).toBe('constructor');
  });
});
