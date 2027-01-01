import { Link } from "react-router-dom";

import type { PolicyConfigResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatCost, formatNumber, formatPercent } from "../../lib/utils";

type GatePolicy = PolicyConfigResponse & { prompt_promotion_gate?: boolean; prompt_gate_min_pass_rate?: number; prompt_gate_min_items?: number; prompt_gate_max_cost_usd?: number | null; prompt_gate_max_leaks?: number | null };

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
            <div>
              <dt>Run cost at most</dt>
              <dd>{policy.prompt_gate_max_cost_usd == null ? "No limit" : formatCost(policy.prompt_gate_max_cost_usd)}</dd>
            </div>
            <div>
              <dt>Attacks allowed through</dt>
              <dd>{policy.prompt_gate_max_leaks == null ? "Not checked" : formatNumber(policy.prompt_gate_max_leaks)}</dd>
            </div>
          </dl>
        )}
      </Loaded>
    </Panel>
  );
}
