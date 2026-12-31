import { Link } from "react-router-dom";

import type { PolicyConfigResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatNumber, formatPercent } from "../../lib/utils";

type GatePolicy = PolicyConfigResponse & { prompt_promotion_gate?: boolean; prompt_gate_min_pass_rate?: number; prompt_gate_min_items?: number };

/** The gate the gateway really applies when a prompt is promoted. */
export function ReleaseGate() {
  const query = useApi<GatePolicy>("/api/v1/organizations/current/policy");

  return (
    <Panel title="Release gate" action={<Link to="/policy">Change in Policy</Link>}>
      <Loaded query={query}>
        {(policy) => (
          <dl className="facts">
            <div>
              <dt>Gate on prompt promotion</dt>
              <dd>{policy.prompt_promotion_gate ? "On" : "Off"}</dd>
            </div>
            <div>
              <dt>Pass rate at least</dt>
              <dd>{policy.prompt_gate_min_pass_rate == null ? "—" : formatPercent(policy.prompt_gate_min_pass_rate, 0)}</dd>
            </div>
            <div>
              <dt>Items at least</dt>
              <dd>{policy.prompt_gate_min_items == null ? "—" : formatNumber(policy.prompt_gate_min_items)}</dd>
            </div>
          </dl>
        )}
      </Loaded>
    </Panel>
  );
}
