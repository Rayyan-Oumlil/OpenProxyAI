import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatPercent } from "../../lib/utils";

interface Summary {
  groups: { group: string; count: number; mean: number }[];
}

export function ModelRatings() {
  const query = useApi<Summary>("/api/v1/scores/summary?group_by=model&score_name=thumbs");

  return (
    <Panel title="Rated helpful, by model">
      <Loaded query={query}>
        {({ groups }) =>
          groups.length === 0 ? (
            <p className="trace-note">No ratings from people yet.</p>
          ) : (
            <dl className="facts">
              {[...groups]
                .sort((a, b) => b.mean - a.mean)
                .map((model) => (
                  <div key={model.group}>
                    <dt>{model.group}</dt>
                    <dd>{formatPercent(model.mean, 0)}</dd>
                  </div>
                ))}
            </dl>
          )
        }
      </Loaded>
    </Panel>
  );
}
