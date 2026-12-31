import { Panel } from "../../components/screen/Panel";
import { formatNumber } from "../../lib/utils";

export type DlpActivity = { masked: number; top_people: { person: string; incidents: number }[] };

export function TopPeople({ people }: { people: DlpActivity["top_people"] }) {
  return (
    <Panel title="Who triggers most">
      {people.length === 0 ? <p className="trace-note">No one yet.</p> : null}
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
