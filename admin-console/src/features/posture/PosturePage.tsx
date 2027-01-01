import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";

type Finding = { check: string; severity: "high" | "medium" | "low"; title: string; fix: string; asset_id: string | null; asset_name: string | null };
type Analytics = { stopped_by_reason: { reason: string; count: number }[]; stopped_per_day: number[] };

export function PosturePage() {
  const posture = useApi<{ findings: Finding[] }>("/api/v1/posture");
  const analytics = useApi<Analytics>("/api/v1/posture/analytics");

  return (
    <section className="page-wrap">
      <PageHeader title="Security posture" description="What is at risk in your setup, from your own records. Nothing is changed for you." />
      <Loaded query={posture}>
        {({ findings }) => (
          <>
            <StatStrip
              stats={(["high", "medium", "low"] as const).map((s) => ({ label: `${s[0].toUpperCase()}${s.slice(1)} findings`, value: String(findings.filter((f) => f.severity === s).length) }))}
            />
            <Panel title="Findings">
              {findings.length === 0 ? (
                <p className="trace-note">Nothing to fix.</p>
              ) : (
                <ul className="stack-form">
                  {findings.map((f) => (
                    <li key={`${f.check}:${f.asset_id}:${f.title}`} className="composer__row">
                      <strong>{f.title}</strong>
                      {f.asset_name ? <span>{f.asset_name}</span> : null}
                      <span className="trace-note">{f.severity}</span>
                      <Link to={f.fix} aria-label={`Fix: ${f.asset_name ?? f.title}`}>
                        Fix
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </>
        )}
      </Loaded>
      <Panel title="Why requests were stopped, last 30 days">
        <Loaded query={analytics}>
          {({ stopped_by_reason }) =>
            stopped_by_reason.length === 0 ? (
              <p className="trace-note">Nothing was stopped.</p>
            ) : (
              <ul className="stack-form">
                {stopped_by_reason.map((r) => (
                  <li key={r.reason}>
                    {r.reason}: {r.count}
                  </li>
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
    </section>
  );
}
