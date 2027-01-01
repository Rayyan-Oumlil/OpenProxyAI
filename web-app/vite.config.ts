import fs from 'node:fs';
import path from 'node:path';
import { defineConfig } from 'vite';

// The pages are generated in .site/ by scripts/build-pages.mjs; run it before vite (the npm scripts do).
const root = path.resolve(__dirname, '.site');
const pages = () =>
  fs.existsSync(root)
    ? fs.readdirSync(root, { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.html') && !f.startsWith('public'))
    : [];

export default defineConfig({
  root,
  appType: 'mpa',
  publicDir: path.join(root, 'public'),
  server: { fs: { allow: [__dirname] } },
  build: {
    outDir: path.resolve(__dirname, 'dist'),
    emptyOutDir: true,
    rollupOptions: { input: pages().map((f) => path.join(root, f)) },
  },
});
