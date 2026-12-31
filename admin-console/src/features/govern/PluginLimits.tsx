import { Panel } from "../../components/screen/Panel";

const LIMITS: [string, string][] = [
  ["It can", "Add a restriction"],
  ["It cannot", "Allow something your policy refuses"],
  ["If it fails while enforcing", "The request is blocked"],
];

export function PluginLimits() {
  return (
    <Panel title="What a plugin can do">
      <dl className="facts">
        {LIMITS.map(([term, detail]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{detail}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}
