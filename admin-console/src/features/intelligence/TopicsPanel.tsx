import { Panel } from "../../components/screen/Panel";
import { formatPercent } from "../../lib/utils";
import type { QuestionInsights } from "../../sample-data/intelligence";

export function TopicsPanel({ topics }: { topics: QuestionInsights["topics"] }) {
  return (
    <Panel title="What people ask about">
      <dl className="facts">
        {topics.map(({ topic, share }) => (
          <div key={topic}>
            <dt>{topic}</dt>
            <dd>{formatPercent(share, 0)}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}
