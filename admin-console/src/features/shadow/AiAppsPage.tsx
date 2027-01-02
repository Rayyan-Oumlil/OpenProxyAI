import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { useSend } from "../review/send";

type Apps = {
  apps: { app: string; name: string; people: number; visits: number; personal_accounts: number; status: string }[];
  apps_found: number;
  not_approved: number;
  people_covered: number;
  people_total: number;
};

const STATUSES = { approved: "Approved", not_approved: "Not approved", in_review: "In review" };

export function AiAppsPage() {
  const apps = useApi<Apps>("/api/v1/shadow/apps");
  const send = useSend();

  return (
    <section className="page-wrap">
      <PageHeader
        title="AI apps"
        description="The AI services and editor tools people use, from the browser and VS Code extensions. Names and counts only, kept for 90 days."
        actions={
          <Link to="/access-rules" className="btn-link btn-link--primary">
            Access rules
          </Link>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Loaded query={apps}>
        {(data) => (
          <>
            <StatStrip
              stats={[
                { label: "AI apps found", value: formatNumber(data.apps_found), note: "Last 30 days" },
                { label: "Not approved", value: formatNumber(data.not_approved) },
                { label: "People covered", value: `${data.people_covered} of ${data.people_total}`, note: "Have the extension" },
              ]}
            />
            <Panel title="Services">
              {data.apps.length === 0 ? (
                <p className="trace-note">Nothing reported yet. Install the browser extension on a computer to start.</p>
              ) : (
                <ul className="stack-form">
                  {data.apps.map((a) => (
                    <li key={a.app} className="composer__row">
                      <strong>{a.name}</strong>
                      <span>
                        {formatNumber(a.people)} people · {formatNumber(a.visits)} visits
                      </span>
                      <label className="inline-control">
                        Status
                        <select aria-label={`Status of ${a.name}`} value={a.status} disabled={send.isPending}
                          onChange={(e) => send.mutate({ method: "put", path: `/api/v1/shadow/apps/${a.app}`, body: { status: e.target.value } })}>
                          <option value="not_reviewed" disabled>
                            Not reviewed
                          </option>
                          {Object.entries(STATUSES).map(([key, text]) => (
                            <option key={key} value={key}>
                              {text}
                            </option>
                          ))}
                        </select>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </>
        )}
      </Loaded>
    </section>
  );
}
