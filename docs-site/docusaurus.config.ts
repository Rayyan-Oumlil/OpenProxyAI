import path from 'node:path';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';

import remarkBlog from './src/plugins/remarkBlog.mjs';
import remarkDesign from './src/plugins/remarkDesign.mjs';
import {codeTheme} from './src/components/design/codeTheme';

// This runs in Node.js - Don't use client-side code here (browser APIs, JSX...)

const BLOG = path.join(__dirname, 'blog');
const DEFAULT_AUTHOR = 'rayyan'; // a key in blog/authors.yml

const config: Config = {
  title: 'OpenProxyAI LLM gateway docs',
  tagline: 'The control plane for enterprise AI',
  favicon: 'img/logo.svg',

  future: {
    v4: true,
  },

  url: 'https://docs.openproxyai.com',
  baseUrl: '/',

  organizationName: 'openproxyai',
  projectName: 'openproxyai-docs',

  onBrokenLinks: 'throw',
  onBrokenAnchors: 'warn',

  markdown: {
    mermaid: true,
    parseFrontMatter: async (params) => {
      const parsed = await params.defaultParseFrontMatter(params);
      const isPost = path.dirname(path.resolve(params.filePath)) === BLOG;
      return isPost ? {...parsed, frontMatter: {authors: DEFAULT_AUTHOR, ...parsed.frontMatter}} : parsed;
    },
  },
  themes: ['@docusaurus/theme-mermaid'],
  clientModules: [require.resolve('./src/clientModules/analytics.ts')],

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  plugins: [
    './src/plugins/searchIndex.mjs',
    './src/plugins/blogPosts.mjs',
    [
      '@docusaurus/plugin-client-redirects',
      {
        redirects: [
          {from: '/api-reference/more-endpoints', to: '/api-reference/other-endpoints'},
          {from: '/api-reference/embeddings', to: '/api-reference/other-endpoints'},
          {from: '/api-reference/models', to: '/api-reference/other-endpoints'},
          {from: '/api-reference/health', to: '/api-reference/overview'},
          {from: '/api-reference/analytics-query', to: '/api-reference/analytics'},
          {from: '/api-reference/organizations', to: '/api-reference/organizations-teams-users'},
          {from: '/api-reference/teams', to: '/api-reference/organizations-teams-users'},
          {from: '/api-reference/users', to: '/api-reference/organizations-teams-users'},
          {from: '/api-reference/api-keys', to: '/api-reference/keys'},
          {from: '/api-reference/provider-keys', to: '/api-reference/keys'},
          {from: '/api-reference/webhooks-api', to: '/guides/webhooks'},
          {from: '/admin-console/managing-teams', to: '/admin-console/managing-your-organization'},
          {from: '/admin-console/managing-policies', to: '/admin-console/managing-your-organization'},
          {from: '/admin-console/billing', to: '/admin-console/managing-your-organization'},
          {from: '/guides/prompt-playground', to: '/guides/prompts'},
          {from: '/guides/prompt-promotion', to: '/guides/prompts'},
          {from: '/guides/configuring-sso', to: '/guides/sso-and-scim'},
          {from: '/guides/configuring-scim', to: '/guides/sso-and-scim'},
          {from: '/guides/deploying-with-docker-compose', to: '/guides/deployment'},
          {from: '/guides/deploying-with-helm', to: '/guides/deployment'},
          {from: '/guides/compliance-templates', to: '/security/compliance-templates'},
          {from: '/security/hipaa-template', to: '/security/compliance-templates'},
          {from: '/security/pci-template', to: '/security/compliance-templates'},
          {from: '/security/fedramp-template', to: '/security/compliance-templates'},
          {from: '/integrations/openai-sdk-compatibility', to: '/integrations/openai-sdk-and-frameworks'},
          {from: '/integrations/langchain', to: '/integrations/openai-sdk-and-frameworks'},
          {from: '/guides/semantic-cache-tuning', to: '/core-concepts/caching'},
          {from: '/guides/data-residency', to: '/security/data-residency'},
        ],
      },
    ],
  ],

  presets: [
    [
      'classic',
      {
        docs: {
          sidebarPath: './sidebars.ts',
          routeBasePath: '/',
          beforeDefaultRemarkPlugins: [remarkDesign],
          editUrl: 'https://github.com/Rayyan-Oumlil/OpenProxyAI/blob/main/docs-site/',
        },
        blog: {
          routeBasePath: 'blog',
          beforeDefaultRemarkPlugins: [remarkBlog],
          blogTitle: 'LLM gateway engineering blog',
          blogDescription: 'Engineering notes on running an LLM control plane — architecture, security, and what actually happens inside the request pipeline.',
          // One page holds every post, so the search box on the index covers all of them.
          postsPerPage: 'ALL',
          blogSidebarCount: 0,
          showReadingTime: true,
          feedOptions: {
            type: ['rss', 'atom'],
            xslt: true,
            title: 'OpenProxyAI Blog',
            description: 'Engineering notes on running an LLM control plane.',
            copyright: `Copyright © ${new Date().getFullYear()} OpenProxyAI`,
          },
          onInlineTags: 'warn',
          onInlineAuthors: 'warn',
          onUntruncatedBlogPosts: 'warn',
        },
        theme: {
          customCss: ['./src/css/design.css', './src/css/custom.css', './src/css/blog.css'],
        },
        sitemap: {
          changefreq: 'weekly',
          priority: 0.5,
        },
      } satisfies Preset.Options,
    ],
  ],

  headTags: [
    {tagName: 'link', attributes: {rel: 'stylesheet', href: 'https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap'}},
    {
      tagName: 'script',
      attributes: {type: 'application/ld+json'},
      innerHTML: JSON.stringify({
        '@context': 'https://schema.org',
        '@type': 'WebSite',
        name: 'OpenProxyAI Docs',
        alternateName: 'OpenProxyAI LLM gateway docs',
        url: 'https://docs.openproxyai.com',
        publisher: {'@type': 'Organization', '@id': 'https://openproxyai.com/#organization', name: 'OpenProxyAI', url: 'https://openproxyai.com'},
      }),
    },
  ],

  themeConfig: {
    image: 'img/og-image.png',
    metadata: [
      {name: 'description', content: 'Documentation for OpenProxyAI, the source-available, self-hosted LLM gateway. Setup, API reference, policies, security, and deployment guides.'},
      {name: 'og:type', content: 'website'},
      {name: 'og:site_name', content: 'OpenProxyAI Docs'},
      {name: 'twitter:card', content: 'summary_large_image'},
    ],
    mermaid: {theme: {light: 'neutral', dark: 'dark'}},
    colorMode: {
      defaultMode: 'light',
      respectPrefersColorScheme: false,
    },
    prism: {
      theme: codeTheme,
      darkTheme: codeTheme,
      additionalLanguages: ['bash', 'python', 'json', 'yaml', 'sql'],
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
