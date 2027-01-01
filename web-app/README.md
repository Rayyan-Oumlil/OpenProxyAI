# OpenProxyAI website

The marketing site, in English and French. Static pages built with Vite and deployed on Vercel. It is separate from the admin console in `../admin-console`.

```bash
npm ci
npm run dev      # generate the pages and start the dev server
npm run lint
npm test
npm run build    # generate, type-check and build
```

## How a page is made

| Where | What |
|---|---|
| `design/<Name>.dc.html` | The page as drawn on the design canvas: styles, markup and behaviour. `<Name>Fr` is the French version. |
| `scripts/routes.mjs` | The address and title of each design file |
| `scripts/build-pages.mjs` | Writes one pre-rendered page per address to `.site/` (not committed) |
| `src/runtime.ts` | Runs a page's behaviour in the browser, and the analytics |
| `public/images/site/` | Console pictures used by the pages |

To change a page, replace its design file (or edit it) and rebuild. The dev server does not watch `design/`: run `npm run pages` after an edit.

## Rules the pages keep

- No inline scripts or `on…` handlers: the Content-Security-Policy in `vercel.json` blocks them, and the build fails on them.
- A link to a design page that has no address in `scripts/routes.mjs` fails the build.
- A canvas image (`/_blob/…`) must be saved in `public/images/site` and listed in `build-pages.mjs`.
- One `<h1>` per page. Keep `public/robots.txt`, `public/llms.txt` and `public/og-image.png`.
