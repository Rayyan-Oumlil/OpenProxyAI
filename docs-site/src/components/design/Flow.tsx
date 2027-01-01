import React from 'react';

interface Step {
  t: string;
  s: string;
  x: string;
  c: string;
}

/** The design's drawing of a request path, in place of the Markdown's mermaid diagram. */
export default function Flow({steps}: {steps: string}): React.JSX.Element {
  const list = JSON.parse(steps) as Step[];
  return (
    <ol className={list.length > 5 ? 'fl six' : 'fl'}>
      {list.map((step, i) => (
        <li key={i}>
          <div className="bx">
            <b>{step.t}</b>
            <span>{step.s}</span>
          </div>
          {step.x && <span className={`x ${step.c}`}>{step.x}</span>}
        </li>
      ))}
    </ol>
  );
}
