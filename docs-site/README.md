# Website

This website is built using [Docusaurus](https://docusaurus.io/), a modern static website generator.

## Installation

```bash
npm install
```

**Note**: feel free to use the package manager of your choice.

## Local Development

```bash
npm run start
```

This command starts a local development server and opens up a browser window. Most changes are reflected live without having to restart the server.

## Build

```bash
npm run build
```

This command generates static content into the `build` directory and can be served using any static contents hosting service.

## Deployment

Using SSH:

```bash
USE_SSH=true npm run deploy
```

Not using SSH:

```bash
GIT_USER=<Your GitHub username> npm run deploy
```

If you are using GitHub Pages for hosting, this command is a convenient way to build the website and push to the `gh-pages` branch.

## Design

The docs follow the "OpenProxyAI docs" design canvas. Pages are still written in Markdown.

- `src/css/design.css` is the canvas stylesheet; `custom.css` holds what Docusaurus needs around it.
- `src/plugins/remarkDesign.mjs` lays Markdown out: endpoint cards, field lists, and code beside the words on API pages.
- `src/data/nav.json` is the order of the header, sidebar and home page. Add a new page there.
- `src/data/flows.json` replaces the mermaid diagrams of the same page; `examples.json` adds language tabs.

