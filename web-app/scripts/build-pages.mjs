// Turns the design pages (web-app/design/*.dc.html, copied from the design canvas) into the website Vite builds:
// one pre-rendered HTML file per address in .site/, plus the behaviour of each page as a module (a strict
// Content-Security-Policy allows no inline script). To change a page, replace its design file.
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { ROUTES, addressOf } from './routes.mjs';

const SITE = 'https://openproxyai.com';
const DESIGN = path.resolve('design');
const OUT = path.resolve('.site');

/** Images the canvas stores under an id, served from public/images/site. */
const IMAGES = {
  '1ed949428a19603ac9f43f4e2783d8e3': 'burn',
  '20302fa6b21788825e8967efce26e8ea': 'costmodels',
  '1e58292b99e96874be91402f92d4afd5': 'ratings',
  ad41b6355d32b1871a88c70232fc4ba9: 'timing',
  '3dc559e65a6112324a4556e81242cfa4': 'keys',
};

const escape = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const unescape = (s) => s.replace(/&quot;/g, '"').replace(/&#x27;|&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const plain = (html) => unescape(html.replace(/<[^>]*>/g, ' ')).replace(/\s+/g, ' ').trim();
const fill = (template, values) => template.replace(/{{\s*([\w.]+)\s*}}/g, (_, key) => String(values[key] ?? ''));

const ATTRIBUTE = /([^\s"'>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'))?/g;
const TAG = /<([a-zA-Z][\w:-]*)((?:\s+[^\s"'>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'))?)*)(\s*\/?)>/g;

/** The values the page starts with, so that the pre-rendered markup is what a reader first sees. */
function initialValues(logic, name) {
  if (!logic) return {};
  const window = { matchMedia: () => ({ matches: false }) };
  const context = vm.createContext({ window });
  const Page = vm.runInContext(`class DCLogic { constructor(p = {}) { this.props = p; this.state = {}; } }\n${logic}\n;Component`, context, { filename: name });
  return new Page({}).renderVals();
}

function render(body, values, name) {
  if (/<script\b|javascript:/i.test(body)) throw new Error(`${name}: a script in the markup is not allowed`);
  const markup = body.replace(TAG, (tag, element, attributes, close) => {
    const bound = {};
    const events = [];
    const out = [];
    for (const [, key, double, single] of attributes.matchAll(ATTRIBUTE)) {
      const value = double ?? single;
      if (/^on/i.test(key)) {
        const handler = value?.match(/^{{\s*(\w+)\s*}}$/)?.[1];
        if (!handler) throw new Error(`${name}: inline handler ${key}="${value}" is not allowed`);
        events.push(`${key.slice(2).toLowerCase()}:${handler}`);
      } else if (key === 'data-discover') {
        continue;
      } else if (value === undefined) {
        out.push(key);
      } else if (value.includes('{{')) {
        bound[key] = unescape(value);
        out.push(`${key}="${escape(fill(unescape(value), values))}"`);
      } else {
        out.push(double === undefined ? `${key}='${value}'` : `${key}="${value}"`);
      }
    }
    if (Object.keys(bound).length) out.push(`data-b="${escape(JSON.stringify(bound))}"`);
    if (events.length) out.push(`data-on="${events.join(' ')}"`);
    return `<${element}${out.length ? ' ' : ''}${out.join(' ')}${close}>`;
  });
  return markup.replace(/>([^<>]*{{[^<>]*)</g, (_, text) =>
    `><span style="display:contents" data-b="${escape(JSON.stringify({ '#': unescape(text) }))}">${escape(fill(unescape(text), values))}</span><`);
}

/** Canvas addresses (links between design files, stored images) become the site's. */
const localise = (text) =>
  text
    .replace(/href="(\w+)\.dc\.html(#[\w-]*)?"/g, (_, file, hash = '') => `href="${addressOf(file)}${hash}"`)
    .replace(/\/_blob\/([0-9a-f]{32})/g, (blob, id) => {
      if (!IMAGES[id]) throw new Error(`Unknown canvas file ${blob}: save it in public/images/site and list it in IMAGES`);
      return `/images/site/${IMAGES[id]}.webp`;
    })
    .replace(/(['"])Geist Mono\1/g, "'Geist Mono Variable'")
    .replace(/(['"])Geist\1/g, "'Geist Variable'");

function read(file) {
  const name = file.replace('.dc.html', '');
  const source = fs.readFileSync(path.join(DESIGN, file), 'utf8').replace(/\r\n/g, '\n');
  const helmet = source.match(/<helmet>([\s\S]*?)<\/helmet>/);
  const end = source.indexOf('</x-dc>');
  if (!helmet || end < 0) throw new Error(`${file}: not a design page`);
  const logic = source.match(/<script type="text\/x-dc"[^>]*>([\s\S]*?)<\/script>/)?.[1].trim();
  const style = [...helmet[1].matchAll(/<style>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join('\n');
  const body = source.slice(helmet.index + helmet[0].length, end).trim();
  return { name, logic, style: localise(style), body: localise(render(body, initialValues(logic, name), name)) };
}

function head({ name, body }) {
  const french = name.endsWith('Fr');
  const english = french ? name.slice(0, -2) : name;
  const [, label, frenchLabel] = ROUTES[english];
  const own = french ? (frenchLabel ?? label) : label;
  // "OpenProxyAI" alone is read by search engines as "open proxy": every title says what it is.
  const title = own.startsWith('OpenProxyAI') ? own : `${own} | OpenProxyAI${french ? ', passerelle LLM' : ' LLM gateway'}`;
  const paragraphs = [...body.matchAll(/<p\b[^>]*>([\s\S]*?)<\/p>/g)].map((m) => plain(m[1]));
  const description = paragraphs.find((p) => p.length > 50) ?? plain(body.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/)?.[1] ?? title);
  const url = SITE + addressOf(name);
  const twin = [english, `${english}Fr`].every((page) => fs.existsSync(path.join(DESIGN, `${page}.dc.html`)));
  const links = name.startsWith('Missing')
    ? ['<meta name="robots" content="noindex" />']
    : [
        `<link rel="canonical" href="${url}" />`,
        ...(twin ? [['en', english], ['fr', `${english}Fr`], ['x-default', english]].map(([lang, page]) => `<link rel="alternate" hreflang="${lang}" href="${SITE}${addressOf(page)}" />`) : []),
      ];
  const names = { name: 'OpenProxyAI', alternateName: ['OpenProxyAI LLM gateway', 'Open Proxy AI'], url: SITE };
  const publisher = { '@id': `${SITE}/#organization` };
  const identity = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'Organization',
        ...publisher,
        ...names,
        logo: `${SITE}/favicon.svg`,
        sameAs: ['https://github.com/Rayyan-Oumlil/OpenProxyAI', 'https://pypi.org/project/openproxy-ai/'],
      },
      { '@type': 'WebSite', '@id': `${SITE}/#website`, ...names, inLanguage: ['en', 'fr'], publisher },
      {
        '@type': 'SoftwareApplication',
        '@id': `${SITE}/#software`,
        ...names,
        description,
        applicationCategory: 'DeveloperApplication',
        applicationSubCategory: 'LLM gateway',
        operatingSystem: 'Docker, Kubernetes',
        license: 'https://mariadb.com/bsl11/',
        softwareHelp: 'https://docs.openproxyai.com',
        publisher,
      },
    ],
  };
  return [
    '<meta charset="utf-8" />',
    '<meta name="viewport" content="width=device-width, initial-scale=1" />',
    '<link rel="icon" type="image/svg+xml" href="/favicon.svg" />',
    `<title>${escape(title)}</title>`,
    `<meta name="description" content="${escape(description)}" />`,
    ...links,
    '<meta property="og:type" content="website" />',
    `<meta property="og:locale" content="${french ? 'fr_CA' : 'en_US'}" />`,
    '<meta property="og:site_name" content="OpenProxyAI" />',
    `<meta property="og:title" content="${escape(title)}" />`,
    `<meta property="og:description" content="${escape(description)}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${SITE}/og-image.png" />`,
    '<meta name="twitter:card" content="summary_large_image" />',
    name === 'Home' ? `<script type="application/ld+json">${JSON.stringify(identity)}</script>` : '',
  ].filter(Boolean).join('\n');
}

const pages = fs.readdirSync(DESIGN).filter((f) => f.endsWith('.dc.html')).sort().map(read);

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(path.join(OUT, 'js'), { recursive: true });

const modules = new Map();
function moduleFor(logic) {
  const key = logic ? createHash('sha256').update(logic).digest('hex').slice(0, 10) : 'static';
  if (!modules.has(key)) {
    modules.set(key, true);
    fs.writeFileSync(
      path.join(OUT, 'js', `${key}.js`),
      logic
        ? `import '../../src/styles';\nimport { DCLogic, mount } from '../../src/runtime';\n\n${logic}\n\nmount(Component);\n`
        : `import '../../src/styles';\nimport { mount } from '../../src/runtime';\n\nmount();\n`,
    );
  }
  return `/js/${key}.js`;
}

for (const page of pages) {
  const address = addressOf(page.name);
  const file = address === '/' ? 'index.html' : `${address.slice(1)}.html`;
  fs.mkdirSync(path.dirname(path.join(OUT, file)), { recursive: true });
  // email_off: Cloudflare would otherwise rewrite the sample addresses, and its script crashes on links inside SVG.
  // There is one error page per deployment: a French address without a page is sent to the French one.
  fs.writeFileSync(
    path.join(OUT, file),
    `<!doctype html>\n<html lang="${page.name.endsWith('Fr') ? 'fr' : 'en'}">\n<head>\n${head(page)}\n<style>\n${page.style}\n</style>\n</head>\n<body>\n<!--email_off-->\n${page.body}\n<!--/email_off-->\n<script type="module" src="${moduleFor(page.logic)}"></script>\n${page.name === 'Missing' ? '<script type="module" src="/js/french404.js"></script>\n' : ''}</body>\n</html>\n`,
  );
}
fs.writeFileSync(path.join(OUT, 'js', 'french404.js'), "if (location.pathname.startsWith('/fr/') && location.pathname !== '/fr/404') location.replace('/fr/404');\n");

const today = new Date().toISOString().slice(0, 10);
const publicDir = path.join(OUT, 'public');
fs.cpSync('public', publicDir, { recursive: true });
const urls = pages
  .filter((p) => !p.name.startsWith('Missing'))
  .map((p) => `  <url><loc>${SITE}${addressOf(p.name)}</loc><lastmod>${today}</lastmod></url>`);
fs.writeFileSync(
  path.join(publicDir, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`,
);
console.log(`${pages.length} pages, ${modules.size} behaviours`);
