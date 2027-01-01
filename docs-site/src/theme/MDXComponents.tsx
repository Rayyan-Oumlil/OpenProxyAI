import React, {isValidElement} from 'react';
import MDXComponents from '@theme-original/MDXComponents';

import CodeCard, {type CodeTab} from '@site/src/components/design/CodeCard';
import Flow from '@site/src/components/design/Flow';

const NAMES: Record<string, string> = {bash: 'Shell', sh: 'Shell', shell: 'Shell', python: 'Python', py: 'Python', json: 'JSON', yaml: 'YAML', yml: 'YAML', typescript: 'TypeScript', ts: 'TypeScript', javascript: 'JavaScript', js: 'JavaScript', sql: 'SQL', env: 'Environment', text: 'Text'};

/** Docs and blog code both use the design's card. */
function Pre(props: React.ComponentProps<'pre'>): React.JSX.Element {
  const child = props.children;
  if (!isValidElement<{className?: string; children?: unknown}>(child)) {
    const Original = MDXComponents.pre as React.ComponentType<React.ComponentProps<'pre'>>;
    return <Original {...props} />;
  }
  const lang = /language-(\S+)/.exec(child.props.className ?? '')?.[1] ?? 'text';
  const code = String(child.props.children ?? '');
  return <CodeCard tabs={[{name: NAMES[lang] ?? lang, lang, code}]} />;
}

function Table(props: React.ComponentProps<'table'>): React.JSX.Element {
  return (
    <div className="tw" tabIndex={0}>
      <table {...props} />
    </div>
  );
}

function CodeTabs({tabs}: {tabs: string}): React.JSX.Element {
  return <CodeCard tabs={JSON.parse(tabs) as CodeTab[]} />;
}

export default {...MDXComponents, pre: Pre, table: Table, Flow, CodeTabs};
