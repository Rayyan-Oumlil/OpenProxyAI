import React, {useState} from 'react';
import {Highlight} from 'prism-react-renderer';

import {codeTheme} from './codeTheme';
import {useCopy} from './useCopy';

export interface CodeTab {
  name: string;
  lang: string;
  code: string;
}

/** A dark code block with a copy button; with several tabs, one per language. */
export default function CodeCard({tabs, title}: {tabs: readonly CodeTab[]; title?: string}): React.JSX.Element {
  const [at, setAt] = useState(0);
  const {label, copy} = useCopy();
  const tab = tabs[at] ?? tabs[0];
  const code = tab.code.replace(/\n$/, '');
  return (
    <div className="cd">
      <div className={tabs.length > 1 ? 'ct tt' : 'ct'}>
        {tabs.length > 1 ? (
          tabs.map((item, i) => (
            <button key={item.name} type="button" className={i === at ? 'on' : ''} aria-pressed={i === at} onClick={() => setAt(i)}>
              {item.name}
            </button>
          ))
        ) : (
          <span>{title ?? tab.name}</span>
        )}
        <button type="button" className="cb" onClick={() => copy(code)}>
          {label}
        </button>
      </div>
      <Highlight theme={codeTheme} code={code} language={tab.lang || 'text'}>
        {({tokens, getLineProps, getTokenProps}) => (
          <pre tabIndex={0}>
            {tokens.map((line, i) => (
              <div key={i} {...getLineProps({line})}>
                {line.map((token, j) => (
                  <span key={j} {...getTokenProps({token})} />
                ))}
              </div>
            ))}
          </pre>
        )}
      </Highlight>
    </div>
  );
}
