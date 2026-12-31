import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import { useConfirm } from "../../components/ui/ConfirmDialog";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";

export const ALERTS_PATH = "/api/v1/alert-rules";

const METRICS = {
  error_rate: { name: "Error rate", unit: "%" },
  p95_ms: { name: "95th percentile latency", unit: "ms" },
  spend: { name: "Spend", unit: "dollars" },
  blocked_count: { name: "Stopped requests", unit: "requests" },
  request_count: { name: "Requests", unit: "requests" },
};
const COMPARISONS = { above: "above", below: "below", times_previous: "times the period before" };
const STATES: Record<Rule["state"], { label: string; tone: Tone }> = {
  firing: { label: "Firing", tone: "err" },
  quiet: { label: "Quiet", tone: "ok" },
  new: { label: "New", tone: "soft" },
};

type Metric = keyof typeof METRICS;
type Comparison = keyof typeof COMPARISONS;
type Rule = {
  id: string;
  name: string;
  metric: Metric;
  comparison: Comparison;
  threshold: number;
  window_minutes: number;
  weekdays_only: boolean;
  enabled: boolean;
  state: "firing" | "quiet" | "new";
};

function condition({ metric, comparison, threshold, window_minutes, weekdays_only }: Rule): string {
  const value = metric === "error_rate" ? `${+(threshold * 100).toFixed(2)}%` : metric === "p95_ms" ? `${threshold} ms` : metric === "spend" ? `$${threshold}` : String(threshold);
  const test = comparison === "times_previous" ? `at least ${threshold} times the period before,` : `${COMPARISONS[comparison]} ${value}`;
  return `${METRICS[metric].name} ${test} over ${window_minutes} minutes${weekdays_only ? ", weekdays" : ""}`;
}

function NewRule({ onSaved }: { onSaved: () => void }) {
  const { token } = useAuth();
  const [name, setName] = useState("");
  const [metric, setMetric] = useState<Metric>("error_rate");
  const [comparison, setComparison] = useState<Comparison>("above");
  const [threshold, setThreshold] = useState("");
  const [minutes, setMinutes] = useState("5");
  const [weekdays, setWeekdays] = useState(false);
  // An error rate is typed as a percentage and stored as a share; a multiple of the period before is a plain number.
  const percent = metric === "error_rate" && comparison !== "times_previous";
  const unit = comparison === "times_previous" ? "times" : METRICS[metric].unit;

  const save = useMutation({
    mutationFn: () =>
      apiClient.post(ALERTS_PATH, { name: name.trim(), metric, comparison, threshold: percent ? Number(threshold) / 100 : Number(threshold), window_minutes: Number(minutes), weekdays_only: weekdays }, token!),
    onSuccess: () => {
      setName("");
      setThreshold("");
      onSaved();
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (name.trim()) save.mutate();
  };

  return (
    <form className="composer__row" onSubmit={submit}>
      <label className="inline-control">
        Name
        <input value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="inline-control">
        Watch
        <select value={metric} onChange={(e) => setMetric(e.target.value as Metric)}>
          {Object.entries(METRICS).map(([value, { name: label }]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        When it is
        <select value={comparison} onChange={(e) => setComparison(e.target.value as Comparison)}>
          {Object.entries(COMPARISONS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Threshold ({unit})
        <input type="number" min={0} step="any" required value={threshold} onChange={(e) => setThreshold(e.target.value)} />
      </label>
      <label className="inline-control">
        Over (minutes)
        <input type="number" min={1} max={1440} required value={minutes} onChange={(e) => setMinutes(e.target.value)} />
      </label>
      <label className="row-actions">
        <input type="checkbox" checked={weekdays} onChange={(e) => setWeekdays(e.target.checked)} />
        Weekdays only
      </label>
      <button type="submit" disabled={save.isPending}>
        Add rule
      </button>
      {save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "Could not add the rule"}</p> : null}
    </form>
  );
}

export function AlertRulesPage() {
  const { token } = useAuth();
  const client = useQueryClient();
  const confirm = useConfirm();
  const query = useApi<{ headline: string; rules: Rule[] }>(ALERTS_PATH);

  const refresh = () => client.invalidateQueries({ queryKey: ["api", ALERTS_PATH] });
  const failed = (error: Error) => toast.error(error.message);
  const toggle = useMutation({ mutationFn: (rule: Rule) => apiClient.patch(`${ALERTS_PATH}/${rule.id}`, { enabled: !rule.enabled }, token!), onSuccess: refresh, onError: failed });
  const remove = useMutation({ mutationFn: (id: string) => apiClient.del(`${ALERTS_PATH}/${id}`, token!), onSuccess: refresh, onError: failed });

  async function ask(rule: Rule) {
    if (await confirm({ title: "Delete this rule?", description: `${rule.name} will stop being checked.`, confirmLabel: "Delete rule", destructive: true })) remove.mutate(rule.id);
  }

  const columns: Column<Rule>[] = [
    { key: "name", header: "Alert", cell: (r) => r.name },
    { key: "when", header: "When", cell: condition },
    { key: "state", header: "State", cell: (r) => (r.enabled ? <Chip tone={STATES[r.state].tone}>{STATES[r.state].label}</Chip> : <Chip tone="neutral">Off</Chip>) },
    {
      key: "actions",
      header: "Actions",
      cell: (r) => (
        <div className="row-actions">
          <button type="button" className="btn-link" aria-label={`Turn ${r.enabled ? "off" : "on"} ${r.name}`} onClick={() => toggle.mutate(r)}>
            {r.enabled ? "Turn off" : "Turn on"}
          </button>
          <button type="button" className="btn-link" aria-label={`Delete ${r.name}`} onClick={() => void ask(r)}>
            Delete
          </button>
        </div>
      ),
    },
  ];

  return (
    <section className="page-wrap">
      <PageHeader title="Alert rules" description="Be told when something breaks, before users tell you." />
      <Panel title="New rule">
        <NewRule onSaved={() => void refresh()} />
      </Panel>
      <Loaded query={query}>
        {({ headline, rules }) => (
          <>
            <p>{headline}</p>
            <Panel flush>
              <SearchTable caption="Alert rules" noun="alerts" rows={rules} columns={columns} getRowId={(r) => r.id} searchText={(r) => r.name} empty={{ title: "No alert rules yet", detail: "Add one above. Alerts go to the webhook, Slack or email set up for your organization." }} />
            </Panel>
          </>
        )}
      </Loaded>
    </section>
  );
}
