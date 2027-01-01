import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";

type Series = { metric: string; values: number[] };

const TITLES: Record<string, string> = { requests: "Requests per day", stopped: "Stopped per day", tool_calls: "Agent tool calls per day" };

export function BaselinesPage() {
  const series = useApi<Series[]>("/api/v1/detections/baselines");

  return (
    <section className="page-wrap">
      <PageHeader title="Baselines" description="The last 30 days, today last." />
      <Loaded query={series}>
        {(rows) => (
          <>
            {rows.map(({ metric, values }) => {
              const top = Math.max(...values, 1);
              return (
                <Panel key={metric} title={TITLES[metric] ?? metric}>
                  <div role="img" aria-label={values.join(", ")} style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 80 }}>
                    {values.map((v, i) => (
                      <span key={i} title={String(v)} style={{ flex: 1, height: `${(v / top) * 100}%`, minHeight: 2, background: "currentColor", opacity: 0.6 }} />
                    ))}
                  </div>
                  <p className="trace-note">
                    Today {formatNumber(values.at(-1) ?? 0)} · highest {formatNumber(Math.max(...values))}
                  </p>
                </Panel>
              );
            })}
          </>
        )}
      </Loaded>
    </section>
  );
}
