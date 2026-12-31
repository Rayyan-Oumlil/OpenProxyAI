import type { PolicyConfigRequest } from "../../api/types";
import { Panel } from "../../components/screen/Panel";
import { formatNumber } from "../../lib/utils";

const RULES: Record<string, string> = {
  enforce: "Enforce: a rule that matches stops the request",
  log_only: "Record only: a match is logged and the request goes through",
  off: "Off: rules are not checked",
};

function steps(policy: PolicyConfigRequest): [string, string][] {
  const allowed = policy.allowed_models?.length ?? 0;
  return [
    ["Someone sends a request", "A person, app or agent"],
    ["The model list is checked", allowed === 0 ? "Empty, so every model is allowed" : `${formatNumber(allowed)} allowed ${allowed === 1 ? "model" : "models"}`],
    ["Your rules run", RULES[policy.enforcement_mode ?? "off"] ?? String(policy.enforcement_mode)],
    ["The decision is recorded", "With the reason"],
  ];
}

/** The saved policy, told as what happens to one request. */
export function RequestPath({ policy }: { policy: PolicyConfigRequest }) {
  return (
    <Panel title="What happens to a request">
      <ol className="plain-list">
        {steps(policy).map(([title, detail], index) => (
          <li key={title}>
            <span className="text-muted">{index + 1}</span>
            <span className="plain-list__main">
              {title}
              <br />
              <span className="text-muted">{detail}</span>
            </span>
          </li>
        ))}
      </ol>
    </Panel>
  );
}
