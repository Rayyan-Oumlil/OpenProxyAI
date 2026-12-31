import { Link } from "react-router-dom";

import { Chip } from "../../components/screen/Chip";
import { Panel } from "../../components/screen/Panel";
import type { Attention } from "./homeData";

interface AttentionPanelProps {
  items: Attention[];
  /** What is still being looked up; nothing is called quiet until it is empty. */
  pending: boolean;
  /** Sources that could not be read. */
  unchecked: string[];
}

export function AttentionPanel({ items, pending, unchecked }: AttentionPanelProps) {
  const quiet = !pending && unchecked.length === 0 && items.length === 0;
  return (
    <Panel title="Needs your attention">
      {items.length > 0 ? (
        <ul className="plain-list">
          {items.map((item) => (
            <li key={item.text}>
              <Chip tone={item.severity === "High" ? "err" : "warn"}>{item.severity}</Chip>
              <span className="plain-list__main">{item.text}</span>
              <span className="text-muted">{item.module}</span>
              <Link to={item.to} className="btn-link" aria-label={`Open: ${item.text}`}>
                Open
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {quiet ? <p className="text-muted">Nothing needs you right now.</p> : null}
      {pending && items.length === 0 ? <p className="text-muted">Checking…</p> : null}
      {unchecked.map((source) => (
        <p key={source} className="trace-note">
          {source} could not be checked.
        </p>
      ))}
    </Panel>
  );
}
