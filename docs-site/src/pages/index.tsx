import React, {useState} from 'react';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';

import CodeSample from '@site/src/components/design/CodeSample';
import {JOBS, STAGES} from '@site/src/components/design/homeData';
import {hrefOf, NAV} from '@site/src/components/design/nav';
import {useOpenSearch} from '@site/src/components/design/SearchContext';

const TABS = NAV.slice(0, 3);

export default function Home(): React.JSX.Element {
  const openSearch = useOpenSearch();
  const [stage, setStage] = useState(2);
  const [tab, setTab] = useState(TABS[0].id);
  const [, stageText, stageDoc] = STAGES[stage];
  const groups = (TABS.find((item) => item.id === tab) ?? TABS[0]).groups;

  return (
    <Layout title="Documentation" description="Documentation for OpenProxyAI: one address for every model, with your rules, your limits and your log.">
      <main className="hm">
        <section className="he">
          <div>
            <h1>
              <span>One address.</span> <span>Every model.</span>
            </h1>
            <p className="lp">Call GPT, Claude, Gemini, Mistral or your own models with the same code. Every request follows your rules, your limits and your log.</p>
            <button type="button" className="bs" onClick={openSearch}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
                <circle cx="11" cy="11" r="6.5" />
                <path d="M16 16l4.5 4.5" />
              </svg>
              <span>Search the docs</span>
            </button>
            <div className="pq">
              <Link to="/getting-started/quickstart">Quickstart</Link>
              <Link to="/api-reference/chat-completions">Chat completions</Link>
              <Link to="/guides/mcp-gateway">MCP gateway</Link>
            </div>
          </div>
          <CodeSample />
        </section>

        <section>
          <h2>What do you want to do?</h2>
          <div className="wt">
            {JOBS.map(([title, text, doc]) => (
              <Link key={doc} to={hrefOf(doc)}>
                <div>
                  <b>{title}</b>
                  <span>{text}</span>
                </div>
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M5 12h14M13 6l6 6-6 6" />
                </svg>
              </Link>
            ))}
          </div>
        </section>

        <section className="nt">
          <h2>What happens to every request</h2>
          <div className="st6">
            {STAGES.map(([name], i) => (
              <button key={name} type="button" className={i === stage ? 'on' : ''} aria-pressed={i === stage} data-n={i + 1} onClick={() => setStage(i)}>
                {name}
              </button>
            ))}
          </div>
          <div className="sx">
            <p>{stageText}</p>
            <Link to={hrefOf(stageDoc)}>Read more</Link>
          </div>
        </section>

        <section>
          <div className="ah">
            <h2>All pages</h2>
            <div className="sg">
              {TABS.map((item) => (
                <button key={item.id} type="button" className={item.id === tab ? 'on' : ''} onClick={() => setTab(item.id)}>
                  {item.name}
                </button>
              ))}
            </div>
          </div>
          <div className="al">
            {groups.map((group) => (
              <div key={group.name}>
                <b>{group.name}</b>
                {group.pages.map((page) => (
                  <Link key={page.doc} to={hrefOf(page.doc)}>
                    {page.label}
                  </Link>
                ))}
              </div>
            ))}
          </div>
        </section>
      </main>
    </Layout>
  );
}
