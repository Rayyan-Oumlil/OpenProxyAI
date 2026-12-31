import type { OrganizationResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { retentionFor } from "../../sample-data/privacy";

export function RetentionPanel() {
  const org = useApi<OrganizationResponse>("/api/v1/organizations/current");

  return (
    <Panel title="How long records are kept">
      <Loaded query={org}>
        {({ plan }) => {
          const kept = retentionFor(plan ?? "community");
          return (
            <dl className="facts">
              <div>
                <dt>Request logs</dt>
                <dd>{kept.request_log_days} days</dd>
              </div>
              <div>
                <dt>Stored prompts</dt>
                <dd>{kept.stored_prompt_days} days</dd>
              </div>
              <div>
                <dt>Conversations not touched</dt>
                <dd>{kept.idle_conversation_days} days</dd>
              </div>
            </dl>
          );
        }}
      </Loaded>
    </Panel>
  );
}
