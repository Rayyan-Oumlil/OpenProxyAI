import { Panel } from "../../components/screen/Panel";
import { formatNumber } from "../../lib/utils";
import type { DlpActivity } from "../../sample-data/dlp";

export function TopPeople({ people }: { people: DlpActivity["top_people"] }) {
  return (
    <Panel title="Who triggers most">
      <dl className="facts">
        {people.map(({ person, incidents }) => (
          <div key={person}>
            <dt>{person}</dt>
            <dd>{formatNumber(incidents)}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}
