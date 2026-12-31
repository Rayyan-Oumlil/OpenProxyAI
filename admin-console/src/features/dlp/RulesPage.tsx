import { Link, useNavigate } from "react-router-dom";

import type { PolicyConfigResponse } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { STATE_TONES } from "../home/ProtectionPanel";
import { CustomRules } from "./CustomRules";
import { contentRules, type Rule } from "./rules";
import { SentenceTest } from "./SentenceTest";

const COLUMNS: Column<Rule>[] = [
  { key: "name", header: "Rule", cell: (r) => <Link to={`/rules/${r.id}`} className="row-link">{r.name}</Link> },
  { key: "detail", header: "What it covers", cell: (r) => r.detail },
  { key: "who", header: "Applies to", cell: () => "Everyone" },
  { key: "state", header: "Action", cell: (r) => <Chip tone={STATE_TONES[r.state]}>{r.state}</Chip> },
];

export function RulesPage() {
  const navigate = useNavigate();
  const policy = useApi<PolicyConfigResponse>("/api/v1/organizations/current/policy");

  return (
    <section className="page-wrap">
      <PageHeader
        title="Rules"
        description="What the gateway checks in every prompt and answer."
        actions={
          <Link to="/policy" className="btn-link btn-link--primary">
            Edit policy
          </Link>
        }
      />
      <Loaded query={policy}>
        {(data) => (
          <>
            <Panel flush>
              <SearchTable
                caption="Policy checks"
                noun="rules"
                rows={contentRules(data)}
                columns={COLUMNS}
                getRowId={(r) => r.id}
                searchText={(r) => `${r.name} ${r.detail} ${r.state}`}
                onRowClick={(r) => navigate(`/rules/${r.id}`)}
                empty={{ title: "No rules", detail: "" }}
              />
            </Panel>
            <CustomRules />
            <SentenceTest model={data.allowed_models[0] ?? "openai/gpt-4o-mini"} />
          </>
        )}
      </Loaded>
    </section>
  );
}
