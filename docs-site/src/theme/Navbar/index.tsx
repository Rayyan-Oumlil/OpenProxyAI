import React, {useEffect, useState} from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import {useColorMode} from '@docusaurus/theme-common';

import {hrefOf, NAV, whereIs} from '@site/src/components/design/nav';
import NavGroups from '@site/src/components/design/NavGroups';
import {useOpenSearch} from '@site/src/components/design/SearchContext';
import {TOPICS} from '@site/src/components/blog/topics';
import {usePosts} from '@site/src/components/blog/usePosts';

const DEMO = 'https://admin-console-ecru.vercel.app/demo';
const TABS = [...NAV.map((tab) => ({id: tab.id, name: tab.name, href: hrefOf(tab.groups[0].pages[0].doc)})), {id: 'blog', name: 'Blog', href: '/blog'}];
const MENU_TABS = NAV.slice(0, 3);
const SITE = [
  {name: 'Website', href: 'https://openproxyai.com'},
  {name: 'Docs', href: 'https://docs.openproxyai.com'},
  {name: 'GitHub', href: 'https://github.com/Rayyan-Oumlil/OpenProxyAI'},
];

const icon = {width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true} as const;

export default function Navbar(): React.JSX.Element {
  const {pathname} = useLocation();
  const {colorMode, setColorMode} = useColorMode();
  const openSearch = useOpenSearch();
  const here = whereIs(pathname);
  const blog = pathname.startsWith('/blog');
  const current = here?.tab.id;
  const posts = usePosts();
  const [menu, setMenu] = useState(false);
  const [menuTab, setMenuTab] = useState(MENU_TABS[0].id);
  const dark = colorMode === 'dark';

  useEffect(() => setMenu(false), [pathname]);

  const toggleMenu = () => {
    setMenuTab(MENU_TABS.find((tab) => tab.id === here?.tab.id)?.id ?? MENU_TABS[0].id);
    setMenu(!menu);
  };

  return (
    <>
      <header className="hd navbar">
        <div>
          <Link className="lg" to={blog ? '/blog' : '/'} aria-label={blog ? 'OpenProxyAI blog, home' : 'OpenProxyAI docs, home'}>
            <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
              <rect width="32" height="32" rx="8" fill="var(--logo)" />
              <g stroke="var(--logoi)" strokeWidth="2.4" strokeLinecap="round" fill="none">
                <path d="M6.5 16h7" />
                <path d="M13.5 16 22 9" />
                <path d="M13.5 16 22 23" />
              </g>
              <g fill="var(--logoi)">
                <circle cx="13.5" cy="16" r="2.6" />
                <circle cx="24.5" cy="8" r="2" />
                <circle cx="24.5" cy="24" r="2" />
              </g>
            </svg>
            <span>
              OpenProxy<i>AI</i>
            </span>
            <em>{blog ? 'Blog' : 'Docs'}</em>
          </Link>
          {blog ? (
            <nav className="bn" aria-label="Site">
              {SITE.map((link) => (
                <a key={link.name} href={link.href}>
                  {link.name}
                </a>
              ))}
            </nav>
          ) : (
            <nav className="tbs" aria-label="Sections">
              {TABS.map((tab) => (
                <Link key={tab.id} className={tab.id === current ? 'on' : ''} to={tab.href}>
                  {tab.name}
                </Link>
              ))}
            </nav>
          )}
          <div className="hr">
            <button type="button" onClick={openSearch} className={blog ? 'ic' : 'sb'} aria-label={blog ? 'Search the blog' : 'Search the docs'}>
              <svg {...icon} width="18" height="18">
                <circle cx="11" cy="11" r="6.5" />
                <path d="M16 16l4.5 4.5" />
              </svg>
              {!blog && <span>Search</span>}
            </button>
            <button type="button" className="ic" onClick={() => setColorMode(dark ? 'light' : 'dark')} aria-label={dark ? 'Use the light theme' : 'Use the dark theme'}>
              {dark ? (
                <svg {...icon}>
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4" />
                </svg>
              ) : (
                <svg {...icon}>
                  <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" />
                </svg>
              )}
            </button>
            <a className="dm" href={DEMO}>
              Live demo
            </a>
            <button type="button" className="ic mb" onClick={toggleMenu} aria-expanded={menu} aria-label={menu ? 'Close the menu' : 'Open the menu'}>
              <svg {...icon} width="22" height="22">
                <path d={menu ? 'M6 6l12 12M18 6 6 18' : 'M4 7h16M4 12h16M4 17h16'} />
              </svg>
            </button>
          </div>
        </div>
      </header>
      {menu && blog && (
        <nav className="dr" aria-label="Menu">
          <div className="tl">Topics</div>
          {TOPICS.map(([id, name]) => (
            <Link key={id} to={id === 'all' ? '/blog' : `/blog?topic=${id}`} onClick={() => setMenu(false)}>
              <span>{name}</span>
              <span>{id === 'all' ? posts.length : posts.filter((post) => post.topic === id).length}</span>
            </Link>
          ))}
          <div className="gp" />
          <div className="tl">OpenProxyAI</div>
          {SITE.map((link) => (
            <a key={link.name} href={link.href}>
              {link.name}
            </a>
          ))}
          <a href={DEMO}>Live demo</a>
        </nav>
      )}
      {menu && !blog && (
        <div className="dr">
          <div className="sg">
            {MENU_TABS.map((tab) => (
              <button key={tab.id} type="button" className={tab.id === menuTab ? 'on' : ''} onClick={() => setMenuTab(tab.id)}>
                {tab.name}
              </button>
            ))}
          </div>
          <nav className="sd" aria-label="Pages">
            <NavGroups tab={MENU_TABS.find((tab) => tab.id === menuTab) ?? MENU_TABS[0]} current={pathname} onFollow={() => setMenu(false)} />
            <section>
              <b>More</b>
              <Link to="/changelog">Changelog</Link>
              <Link to="/blog">Blog</Link>
              <a href={DEMO}>Live demo</a>
            </section>
          </nav>
        </div>
      )}
    </>
  );
}
