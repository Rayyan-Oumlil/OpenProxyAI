import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';

// This runs in Node.js - Don't use client-side code here (browser APIs, JSX...)

// One Dark colours on the site's own surface (--op-surface in custom.css).
const codeTheme = {
  ...prismThemes.oneDark,
  plain: {...prismThemes.oneDark.plain, backgroundColor: '#0d0f14'},
};

const config: Config = {
  title: 'OpenProxyAI Docs',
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
  },
  themes: ['@docusaurus/theme-mermaid'],
  clientModules: [require.resolve('./src/clientModules/analytics.ts')],

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  plugins: [
    './src/plugins/searchIndex.mjs',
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
        },
        blog: {
          routeBasePath: 'blog',
          blogTitle: 'OpenProxyAI Blog',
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
          customCss: './src/css/custom.css',
        },
        sitemap: {
          changefreq: 'weekly',
          priority: 0.5,
        },
      } satisfies Preset.Options,
    ],
  ],

  headTags: [
    {
      tagName: 'script',
      attributes: {type: 'application/ld+json'},
      innerHTML: JSON.stringify({
        '@context': 'https://schema.org',
        '@type': 'WebSite',
        name: 'OpenProxyAI Docs',
        url: 'https://docs.openproxyai.com',
        publisher: {'@type': 'Organization', name: 'OpenProxyAI', url: 'https://openproxyai.com'},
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
    mermaid: {
      theme: {light: 'base', dark: 'base'},
      options: {
        themeVariables: {
          background: '#0f1117',
          primaryColor: '#141720',
          primaryTextColor: '#e7ecf2',
          primaryBorderColor: '#262b36',
          secondaryColor: '#0f1117',
          tertiaryColor: '#0b0d12',
          lineColor: '#35d399',
          textColor: '#e7ecf2',
          mainBkg: '#141720',
          nodeBorder: '#262b36',
          clusterBkg: '#0b0d12',
          clusterBorder: '#1c2029',
          edgeLabelBackground: '#0b0d12',
          fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
          actorBkg: '#141720',
          actorBorder: '#35d399',
          actorTextColor: '#e7ecf2',
          signalColor: '#a8b0bd',
          signalTextColor: '#e7ecf2',
          labelBoxBkgColor: '#141720',
          labelBoxBorderColor: '#35d399',
          labelTextColor: '#e7ecf2',
          noteBkgColor: '#0b0d12',
          noteTextColor: '#a8b0bd',
          noteBorderColor: '#1c2029',
        },
      },
    },
    colorMode: {
      defaultMode: 'dark',
      disableSwitch: true,
      respectPrefersColorScheme: false,
    },
    navbar: {
      title: 'OpenProxyAI',
      logo: {
        alt: 'OpenProxyAI logo',
        src: 'img/logo.svg',
      },
      items: [
        {
          type: 'docSidebar',
          sidebarId: 'docsSidebar',
          position: 'left',
          label: 'Documentation',
        },
        {
          type: 'docSidebar',
          sidebarId: 'guidesSidebar',
          position: 'left',
          label: 'Guides',
        },
        {
          type: 'docSidebar',
          sidebarId: 'apiSidebar',
          position: 'left',
          label: 'API Reference',
        },
        {
          to: '/blog',
          label: 'Blog',
          position: 'left',
        },
        {
          href: 'https://openproxyai.com',
          label: '← Back to site',
          position: 'right',
        },
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {
          title: 'Product',
          items: [
            {label: 'Product', href: 'https://openproxyai.com/product'},
            {label: 'Security', href: 'https://openproxyai.com/security'},
            {label: 'Providers', href: 'https://openproxyai.com/providers'},
            {label: 'Pricing', href: 'https://openproxyai.com/pricing'},
          ],
        },
        {
          title: 'Docs',
          items: [
            {label: 'Getting Started', to: '/'},
            {label: 'API Reference', to: '/api-reference/overview'},
            {label: 'Blog', to: '/blog'},
            {label: 'LLM cost calculator', to: '/tools/llm-cost-calculator'},
          ],
        },
        {
          title: 'Trust',
          items: [
            {label: 'Trust Center', to: '/security/trust-center'},
            {label: 'Changelog', to: '/changelog'},
          ],
        },
      ],
      copyright: `© ${new Date().getFullYear()} OpenProxyAI`,
    },
    prism: {
      theme: codeTheme,
      darkTheme: codeTheme,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
