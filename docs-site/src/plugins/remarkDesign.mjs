import fs from 'node:fs';

/** Lays plain Markdown out the way the docs design draws it. The Markdown stays as it is on GitHub. */
const read = (name) => JSON.parse(fs.readFileSync(new URL(`../data/${name}.json`, import.meta.url), 'utf8'));
const FLOWS = read('flows');
const EXAMPLES = read('examples');

const METHOD_LINE = /^(GET|POST|PUT|PATCH|DELETE|WS|BASE)\s+(\S.*)$/;
const textOf = (node) => node.value ?? (node.children ?? []).map(textOf).join('');

const attribute = (name, value) => ({type: 'mdxJsxAttribute', name, value});
const element = (name, attributes = {}, children = []) => ({
  type: 'mdxJsxFlowElement',
  name,
  attributes: Object.entries(attributes).map(([key, value]) => attribute(key, value)),
  children,
});
const inline = (name, attributes, children) => ({...element(name, attributes, children), type: 'mdxJsxTextElement'});

function endpoints(rows) {
  return element(
    'ul',
    {className: 'ep'},
    rows.map(({method, url, about}) =>
      element('li', {}, [
        inline('span', {className: `mt ${method}`}, [{type: 'text', value: method}]),
        inline('code', {}, [{type: 'text', value: url}]),
        ...(about.length ? [element('p', {}, about)] : []),
      ]),
    ),
  );
}

/** A code block that only lists methods and paths is an endpoint card. */
function asEndpoints(node) {
  if (node.type !== 'code' || (node.lang && node.lang !== 'http')) return null;
  const lines = node.value.split('\n').filter((line) => line.trim());
  const found = lines.map((line) => line.match(METHOD_LINE));
  return lines.length && found.every(Boolean)
    ? endpoints(found.map(([, method, url]) => ({method, url, about: []})))
    : null;
}

/** Tables of headers, fields and parameters read as a list; tables of routes as endpoint cards. */
function asList(node) {
  if (node.type !== 'table') return null;
  const [head, ...rows] = node.children;
  const first = textOf(head.children[0]).trim();
  const columns = head.children.length;
  if (first === 'Endpoint' && rows.every((row) => METHOD_LINE.test(textOf(row.children[0])))) {
    return endpoints(
      rows.map((row) => {
        const [, method, url] = textOf(row.children[0]).match(METHOD_LINE);
        const about = row.children.slice(1).flatMap((cell, i) => [...(i ? [{type: 'text', value: ' · '}] : []), ...cell.children]);
        return {method, url, about};
      }),
    );
  }
  if (!['Header', 'Field', 'Parameter'].includes(first) || columns > 3) return null;
  return element(
    'ul',
    {className: 'pa'},
    rows.map((row) => {
      const name = row.children[0].children;
      const about = row.children[columns - 1].children;
      let note = columns === 3 ? textOf(row.children[1]).trim() : '';
      if (note === 'Yes') note = 'Required';
      if (note === 'No') note = 'Optional';
      return element('li', {}, [
        element('div', {className: 'ph'}, [
          inline('span', {}, name),
          ...(note ? [inline('i', {className: note === 'Required' ? 'Required' : ''}, [{type: 'text', value: note}])] : []),
        ]),
        element('p', {}, about),
      ]);
    }),
  );
}

const codeTabs = (tabs) => element('CodeTabs', {tabs: JSON.stringify(tabs)});

export default function remarkDesign() {
  return (tree, file) => {
    const path = String(file.path ?? '').replaceAll('\\', '/');
    const doc = path.match(/\/docs\/(.+)\.mdx?$/)?.[1];
    if (!doc) return;
    const api = doc.startsWith('api-reference/');
    let flows = 0;

    const walk = (node) => {
      if (!node.children) return;
      node.children = node.children.map((child) => {
        if (child.type === 'code' && child.lang === 'mermaid' && FLOWS[doc]?.[flows]) {
          return element('Flow', {steps: JSON.stringify(FLOWS[doc][flows++])});
        }
        walk(child);
        return asEndpoints(child) ?? asList(child) ?? child;
      });
    };
    walk(tree);

    const title = tree.children.findIndex((node) => node.type === 'heading' && node.depth === 1);
    const head = tree.children.slice(0, title + 1);
    const body = tree.children.slice(title + 1);
    const lede = body.find((node) => node.type !== 'mdxjsEsm');
    if (lede?.type === 'paragraph') lede.data = {hProperties: {className: 'lede'}};

    // One block per heading, so API pages can put each section's code beside its words.
    const sections = [{id: '', depth: 0, nodes: []}];
    for (const node of body) {
      if (node.type === 'heading' && (node.depth === 2 || (api && node.depth === 3))) {
        const id = textOf(node).toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s/g, '-');
        sections.push({id, depth: node.depth, nodes: [node]});
      } else {
        sections.at(-1).nodes.push(node);
      }
    }

    const examples = EXAMPLES[doc];
    const out = sections
      .filter((section) => section.nodes.length)
      .map((section) => {
        let nodes = section.nodes;
        if (examples && examples.section === section.id) {
          const at = nodes.findIndex((node) => node.type === 'code' && node.lang === examples.joins);
          if (examples.joins && at >= 0) {
            const first = {name: 'Python', lang: nodes[at].lang, code: nodes[at].value};
            nodes = nodes.with(at, codeTabs([first, ...examples.tabs]));
          } else if (!examples.joins) {
            nodes = [codeTabs(examples.tabs), ...nodes];
          }
        }
        const right = api ? nodes.filter((node) => node.type === 'code' || node.name === 'CodeTabs') : [];
        const left = nodes.filter((node) => !right.includes(node));
        const kind = ['sc', right.length ? 'two' : '', section.depth === 3 ? 'sub' : ''].filter(Boolean).join(' ');
        return element('div', {className: kind}, [
          element('div', {className: 'l'}, left),
          ...(right.length ? [element('div', {className: 'r'}, right)] : []),
        ]);
      });

    tree.children = [...head, ...out];
  };
}
