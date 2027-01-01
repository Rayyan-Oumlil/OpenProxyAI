import React from 'react';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';

export default function Footer(): React.JSX.Element {
  const blog = useLocation().pathname.startsWith('/blog');
  return (
    <footer className="ft">
      <div>
        <span className="s">© {new Date().getFullYear()} OpenProxyAI, BSL 1.1 license</span>
        <a href="https://openproxyai.com">openproxyai.com</a>
        {blog ? (
          <>
            <a href="https://docs.openproxyai.com">Docs</a>
            <a href="/blog/rss.xml">RSS</a>
          </>
        ) : (
          <Link to="/blog">Blog</Link>
        )}
        <Link to="/tools/llm-cost-calculator">LLM cost calculator</Link>
        <a href="https://github.com/Rayyan-Oumlil/OpenProxyAI">GitHub</a>
        <a href="mailto:support@openproxyai.com">support@openproxyai.com</a>
      </div>
    </footer>
  );
}
