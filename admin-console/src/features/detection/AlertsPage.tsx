import { Link, useNavigate } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";
import { CASES_PATH, DETECTIONS_PATH, describeAlert, moment, type Alert } from "./types";

type Settings = { sensitivity: "low" | "medium" | "high"; weekly_report: boolean };
type Found = { detections: Alert[]; open: number; high: number; median_close_minutes: number | null; settings?: Settings };

function Watching({ settings, send }: { settings: Settings; send: ReturnType<typeof useSend> }) {
  const save = (change: Partial<Settings>) => send.mutate({ method: "put", path: `${DETECTIONS_PATH}/settings`, body: { ...settings, ...change } });
  return (
    <Panel title="How closely to watch">
      <div className="row-actions">
        <label className="inline-control">
          Sensitivity
          <select value={settings.sensitivity} disabled={send.isPending} onChange={(e) => save({ sensitivity: e.target.value as Settings["sensitivity"] })}>
            <option value="low">Low: fewer alerts</option>
            <option value="medium">Medium</option>
            <option value="high">High: more alerts</option>
          </select>
        </label>
        <label className="check-row">
          <input type="checkbox" checked={settings.weekly_report} disabled={send.isPending} onChange={(e) => save({ weekly_report: e.target.checked })} />
          Send a weekly report to your alert channels
        </label>
      </div>
    </Panel>
  );
}

export function AlertsPage() {
  const found = useApi<Found>(DETECTIONS_PATH);
  const send = useSend();
  const navigate = useNavigate();
  const openCase = (alert: Alert) =>
    send.mutate(
      { method: "post", path: CASES_PATH, body: { title: `${describeAlert(alert)}: ${alert.subject_name}`.slice(0, 200), severity: alert.severity, detection_ids: [alert.id] } },
      { onSuccess: (made) => navigate(`/cases/${(made as { id: string }).id}`) },
    );

  return (
    <section className="page-wrap">
      <PageHeader
        title="Alerts"
        description="Unusual behaviour by keys and agents, checked every five minutes. Nothing is blocked until you decide."
        actions={
          <Link to="/cases" className="btn-link btn-link--primary">
            Cases
          </Link>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Loaded query={found}>
        {(data) => (
          <>
            <StatStrip
              stats={[
                { label: "Open alerts", value: String(data.open), note: `${data.high} high` },
                { label: "Median time to close", value: data.median_close_minutes === null ? "—" : `${data.median_close_minutes} min`, note: "Last 30 days" },
              ]}
            />
            {data.settings ? <Watching settings={data.settings} send={send} /> : null}
            <Panel title="Latest">
              {data.detections.length === 0 ? (
                <p className="trace-note">Nothing unusual has been seen.</p>
              ) : (
                <ul className="stack-form">
                  {data.detections.map((a) => (
                    <li key={a.id} className="composer__row">
                      <strong>{describeAlert(a)}</strong>
                      <span>{a.subject_name}</span>
                      <span className="trace-note">
                        {a.severity} · {moment(a.created_at)}
                      </span>
                      {a.case_id ? (
                        <Link to={`/cases/${a.case_id}`}>See the case</Link>
                      ) : (
                        <button type="button" aria-label={`Open a case for ${a.subject_name}`} disabled={send.isPending} onClick={() => openCase(a)}>
                          Open a case
                        </button>
                      )}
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
