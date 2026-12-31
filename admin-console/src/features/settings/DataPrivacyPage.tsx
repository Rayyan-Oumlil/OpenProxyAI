import { Link } from "react-router-dom";

import type { OrganizationResponse, PolicyConfigResponse } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatPercent } from "../../lib/utils";
import { RetentionPanel } from "./RetentionPanel";

type PrivacyPolicy = PolicyConfigResponse & { payload_capture_sample_rate?: number; conversations_enabled?: boolean | null };

const REGIONS: Record<string, string> = { us: "United States", eu: "Europe", ap: "Asia Pacific" };

function PolicyFacts({ policy }: { policy: PrivacyPolicy }) {
  const rate = policy.payload_capture_sample_rate ?? 0;
  return (
    <dl className="facts">
      <div>
        <dt>Prompt and answer text in logs</dt>
        <dd>{rate > 0 ? `Stored for ${formatPercent(rate, 0)} of requests` : "Not stored"}</dd>
      </div>
      <div>
        <dt>Personal data in answers</dt>
        <dd>{policy.response_pii_redact ? "Removed before answers are returned" : "Answers are returned as written"}</dd>
      </div>
      <div>
        <dt>Company chat history</dt>
        <dd>{policy.conversations_enabled === false ? "Turned off" : "Saved for the people in each conversation"}</dd>
      </div>
    </dl>
  );
}

export function DataPrivacyPage() {
  const org = useApi<OrganizationResponse>("/api/v1/organizations/current");
  const policy = useApi<PrivacyPolicy>("/api/v1/organizations/current/policy");

  return (
    <section className="page-wrap">
      <PageHeader
        title="Data and privacy"
        description="What the gateway keeps, and where."
        actions={
          <Link to="/policy" className="btn-link btn-link--primary">
            Edit in Policy
          </Link>
        }
      />
      <div className="split">
        <Panel title="What is kept">
          <Loaded query={policy}>{(data) => <PolicyFacts policy={data} />}</Loaded>
        </Panel>
        <Panel title="Where" action={<Link to="/organization-settings">Change</Link>}>
          <Loaded query={org}>
            {({ data_region }) => (
              <dl className="facts">
                <div>
                  <dt>Data region</dt>
                  <dd>{REGIONS[data_region ?? "us"] ?? data_region}</dd>
                </div>
              </dl>
            )}
          </Loaded>
        </Panel>
      </div>
      <RetentionPanel />
    </section>
  );
}
