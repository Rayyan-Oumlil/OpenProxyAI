import { Link, useParams } from "react-router-dom";

import type { PolicyConfigResponse } from "../../api/types";
import { EmptyState } from "../../components/EmptyState";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { STATE_TONES } from "../home/ProtectionPanel";
import { contentRules, type Rule } from "./rules";

function RuleDetail({ rule }: { rule: Rule }) {
  return (
    <>
      <PageHeader
        title={rule.name}
        description={rule.note}
        actions={
          <Link to="/policy" className="btn-link btn-link--primary">
            Edit in Policy
          </Link>
        }
      />
      <Panel title="Settings">
        <dl className="facts">
          <div>
            <dt>Right now</dt>
            <dd>
              <Chip tone={STATE_TONES[rule.state]}>{rule.state}</Chip>
            </dd>
          </div>
          <div>
            <dt>Covers</dt>
            <dd>{rule.detail}</dd>
          </div>
          <div>
            <dt>Applies to</dt>
            <dd>Everyone in the organization</dd>
          </div>
          {rule.values.length > 0 ? (
            <div>
              <dt>Configured values</dt>
              <dd className="row-actions">
                {rule.values.map((value) => (
                  <Chip key={value}>{value}</Chip>
                ))}
              </dd>
            </div>
          ) : null}
        </dl>
      </Panel>
    </>
  );
}

export function RulePage() {
  const { ruleId } = useParams();
  const policy = useApi<PolicyConfigResponse>("/api/v1/organizations/current/policy");

  return (
    <section className="page-wrap">
      <Loaded query={policy}>
        {(data) => {
          const rule = contentRules(data).find((r) => r.id === ruleId);
          return rule ? <RuleDetail rule={rule} /> : <EmptyState title="No such rule" detail="Pick one from the Rules page." />;
        }}
      </Loaded>
    </section>
  );
}
