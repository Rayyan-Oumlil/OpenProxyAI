import React, {useEffect, useState} from 'react';

import {MODEL_MARKS} from './modelMarks';

const TURN_MS = 2600;

/** The home page's example: the code stays the same while the model changes. */
export default function CodeSample(): React.JSX.Element {
  const [at, setAt] = useState(1);
  const [chosen, setChosen] = useState(false);

  useEffect(() => {
    if (chosen || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const turn = setInterval(() => setAt((i) => (i + 1) % MODEL_MARKS.length), TURN_MS);
    return () => clearInterval(turn);
  }, [chosen]);

  const lines = [
    <><span className="kw">import</span> os</>,
    <><span className="kw">from</span> openproxy <span className="kw">import</span> OpenProxy</>,
    ' ',
    'client = OpenProxy(',
    <>    base_url=<span className="st">"http://localhost:8000"</span>,</>,
    <>    api_key=os.environ[<span className="st">"OPENPROXY_KEY"</span>],</>,
    ')',
    ' ',
    'client.chat.completions.create(',
    <>    model=<span key={at} className="st">"{MODEL_MARKS[at].model}"</span>,</>,
    <>    messages=[{'{'}<span className="st">"role"</span>: <span className="st">"user"</span>,</>,
    <>               <span className="st">"content"</span>: <span className="st">"hello"</span>{'}'}],</>,
    ')',
  ];

  return (
    <div className="cd df">
      <div className="ct pv">
        {MODEL_MARKS.map((mark, i) => (
          <button
            key={mark.name}
            type="button"
            className={i === at ? 'on' : ''}
            aria-pressed={i === at}
            onClick={() => {
              setChosen(true);
              setAt(i);
            }}>
            {mark.icon}
            <span>{mark.name}</span>
          </button>
        ))}
      </div>
      <pre>
        {lines.map((line, i) => (
          <span key={i} className={i === 9 ? 'ln ad' : 'ln'}>
            {line}
          </span>
        ))}
      </pre>
    </div>
  );
}
