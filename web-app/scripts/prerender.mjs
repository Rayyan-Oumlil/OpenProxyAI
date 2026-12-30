// Pre-renders every route to static HTML after `vite build` and `vite build --ssr`,
// writes per-page <head> tags and sitemap.xml.
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const SITE = 'https://openproxyai.com'
const dist = path.resolve('dist')
const ssr = path.resolve('dist-ssr')

const pages = [
  {
    route: '/',
    title: 'OpenProxyAI | Sensitive data and AI agents, under your control',
    description:
      'For security and compliance teams. OpenProxyAI keeps sensitive data away from unapproved AI models, keeps AI agents on approved tools, and records every decision for your auditors. Open source, in your own environment.',
  },
  {
    route: '/product',
    title: 'Product | OpenProxyAI',
    description:
      'How OpenProxyAI works: protection by data sensitivity, budgets and policies, control of AI agents, quality testing, cost savings and reporting that plugs into your security tools.',
  },
  {
    route: '/security',
    title: 'Security and compliance | OpenProxyAI',
    description:
      'Each security control and where to verify it, how your team can test it, and the compliance templates you can configure.',
  },
  {
    route: '/providers',
    title: 'Integrations and models | OpenProxyAI',
    description:
      'Connect hosted AI providers and models you run yourself through one governed layer, with your rules on region, sensitivity and failover.',
  },
  {
    route: '/compare',
    title: 'Compare AI gateways | OpenProxyAI',
    description:
      'Dated comparisons of OpenProxyAI with LiteLLM, Portkey, Helicone, Kong, Cloudflare, OpenRouter and LangChain.',
  },
  {
    route: '/pricing',
    title: 'Pricing | OpenProxyAI',
    description:
      'OpenProxyAI is Apache-2.0 and free to run yourself. Plans change user, key and audit-history limits, and add single sign-on and compliance templates.',
  },
]

// Vercel serves 404.html, with that status, for any address without a file.
const notFound = {
  route: '/404',
  out: '404.html',
  title: 'Page not found | OpenProxyAI',
  description: 'This page does not exist.',
}

const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

const jsonLd = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'Organization',
      name: 'OpenProxyAI',
      url: SITE,
      logo: `${SITE}/og-image.png`,
      sameAs: ['https://github.com/Rayyan-Oumlil/OpenProxyAI', 'https://docs.openproxyai.com'],
    },
    {
      '@type': 'SoftwareApplication',
      name: 'OpenProxyAI',
      applicationCategory: 'DeveloperApplication',
      operatingSystem: 'Linux, macOS, Windows (Docker)',
      license: 'https://www.apache.org/licenses/LICENSE-2.0',
      url: SITE,
      description:
        'Open-source AI governance layer that runs in your own environment: policy enforcement, protection by data sensitivity, budgets and an audit record.',
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
    },
  ],
}

const template = fs.readFileSync(path.join(dist, 'index.html'), 'utf8')
const { render, translate } = await import(pathToFileURL(path.join(ssr, 'entry-server.js')).href)

/** Every page exists in English at its route and in French under /fr. */
const address = (route, lang) => SITE + (lang === 'fr' ? '/fr' : '') + (route === '/' ? '' : route)
const frenchPages = pages.map((p) => ({
  ...p,
  lang: 'fr',
  title: translate('fr', p.title),
  description: translate('fr', p.description),
}))

const alternates = (route) =>
  [['en', 'en'], ['fr', 'fr'], ['x-default', 'en']]
    .map(([hreflang, lang]) => `<link rel="alternate" hreflang="${hreflang}" href="${address(route, lang)}" />`)
    .join('\n    ')

function head(p) {
  const url = address(p.route, p.lang)
  const t = esc(p.title)
  const d = esc(p.description)
  return [
    `<title>${t}</title>`,
    `<meta name="description" content="${d}" />`,
    p.out ? `<meta name="robots" content="noindex" />` : `<link rel="canonical" href="${url}" />\n    ${alternates(p.route)}`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:locale" content="${p.lang === 'fr' ? 'fr_CA' : 'en_US'}" />`,
    `<meta property="og:site_name" content="OpenProxyAI" />`,
    `<meta property="og:title" content="${t}" />`,
    `<meta property="og:description" content="${d}" />`,
    `<meta property="og:url" content="${url}" />`,
    `<meta property="og:image" content="${SITE}/og-image.png" />`,
    `<meta property="og:image:width" content="1200" />`,
    `<meta property="og:image:height" content="630" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${t}" />`,
    `<meta name="twitter:description" content="${d}" />`,
    `<meta name="twitter:image" content="${SITE}/og-image.png" />`,
    p.route === '/' ? `<script type="application/ld+json">${JSON.stringify(jsonLd)}</script>` : '',
  ].join('\n    ')
}

// Remove the placeholder head tags that index.html carries for the dev server.
const stripped = template
  .replace(/<title>[\s\S]*?<\/title>\s*/, '')
  .replace(/<meta (name="(description|twitter:[a-z]+)"|property="og:[a-z:]+")[^>]*>\s*/g, '')

for (const p of [...pages, ...frenchPages, notFound]) {
  const route = p.lang === 'fr' ? `/fr${p.route === '/' ? '' : p.route}` : p.route
  const html = stripped
    .replace('<html lang="en">', `<html lang="${p.lang ?? 'en'}">`)
    .replace('</head>', () => `    ${head(p)}\n  </head>`)
    .replace('<div id="root"></div>', () => `<div id="root">${render(route)}</div>`)
  const out = path.join(dist, p.out ?? path.join(route, 'index.html'))
  fs.mkdirSync(path.dirname(out), { recursive: true })
  fs.writeFileSync(out, html)
  console.log('prerendered', route, `${(html.length / 1024).toFixed(0)} KB`)
}

const today = new Date().toISOString().slice(0, 10)
const urls = [...pages, ...frenchPages]
  .map((p) => `  <url><loc>${p.route === '/' && !p.lang ? `${SITE}/` : address(p.route, p.lang)}</loc><lastmod>${today}</lastmod></url>`)
  .join('\n')
fs.writeFileSync(
  path.join(dist, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`,
)
fs.rmSync(ssr, { recursive: true, force: true })
