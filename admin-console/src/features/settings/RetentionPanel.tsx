import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";

type Retention = { request_log_days: number; stored_prompt_days: number; idle_conversation_days: number };

export function RetentionPanel() {
  const retention = useApi<Retention>("/api/v1/organizations/current/retention");

  return (
    <Panel title="How long records are kept">
      <Loaded query={retention}>
        {(kept) => (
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
        )}
      </Loaded>
    </Panel>
  );
}
