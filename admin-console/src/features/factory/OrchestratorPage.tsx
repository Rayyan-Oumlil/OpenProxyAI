import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/orchestrations";

type Step = { name: string; needs_approval: boolean; state: "waiting" | "done"; output: string | null };
type Run = { id: string; task: string; state: "running" | "approval" | "done" | "failed" | "over_budget" | "cancelled"; steps: Step[]; budget_usd: number; spent_usd: number; error: string | null };
type Chosen = { assistant_id: string; needs_approval: boolean };

const STATES = { running: "Running", approval: "Waiting for approval", done: "Done", failed: "Failed", over_budget: "Stopped at its budget", cancelled: "Cancelled" };

function NewJob({ send }: { send: ReturnType<typeof useSend> }) {
  const assistants = useApi<{ id: string; name: string; status: string }[]>("/api/v1/assistants");
  const published = assistants.data?.filter((a) => a.status === "published") ?? [];
  const [task, setTask] = useState("");
  const [budget, setBudget] = useState("1");
  const [steps, setSteps] = useState<Chosen[]>([]);
  const start = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: PATH, body: { task, budget_usd: Number(budget), steps } }, { onSuccess: () => { setTask(""); setSteps([]); } });
  };
  const named = (id: string) => published.find((a) => a.id === id)?.name ?? id;

  return (
    <Panel title="New job">
      <form className="stack-form" onSubmit={start}>
        <label className="inline-control">
          Task
          <textarea required rows={3} maxLength={10000} value={task} onChange={(e) => setTask(e.target.value)} />
        </label>
        <ol className="stack-form">
          {steps.map((s, i) => (
            <li key={`${s.assistant_id}:${i}`} className="row-actions">
              <strong>{named(s.assistant_id)}</strong>
              <label className="check-row">
                <input type="checkbox" checked={s.needs_approval} onChange={(e) => setSteps(steps.map((x, j) => (j === i ? { ...x, needs_approval: e.target.checked } : x)))} />
                Ask me before this step
              </label>
              <button type="button" aria-label={`Remove step ${i + 1}`} onClick={() => setSteps(steps.filter((_, j) => j !== i))}>
                Remove
              </button>
            </li>
          ))}
        </ol>
        <label className="inline-control">
          Add a step
          <select value="" disabled={steps.length >= 10} onChange={(e) => e.target.value && setSteps([...steps, { assistant_id: e.target.value, needs_approval: false }])}>
            <option value="">Choose a published assistant</option>
            {published.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className="inline-control">
          Budget for the whole job, in dollars
          <input type="number" required min="0.01" max="1000" step="0.01" value={budget} onChange={(e) => setBudget(e.target.value)} />
        </label>
        <button type="submit" disabled={send.isPending || steps.length === 0}>
          Start
        </button>
      </form>
    </Panel>
  );
}

export function OrchestratorPage() {
  const runs = useApi<Run[]>(PATH);
  const send = useSend();

  return (
    <section className="page-wrap">
      <PageHeader title="Orchestrator" description="One job across several assistants: each answer goes to the next, with your approval where you ask for it." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <NewJob send={send} />
      <Loaded query={runs}>
        {(rows) => (
          <>
            {rows.map((r) => (
              <Panel key={r.id} title={r.task}>
                <p className="trace-note">
                  {STATES[r.state]}. ${r.spent_usd.toFixed(4)} of ${r.budget_usd.toFixed(2)}.{r.error ? ` ${r.error}` : ""}
                </p>
                <ol className="stack-form">
                  {r.steps.map((s, i) => (
                    <li key={i}>
                      <strong>{s.name}</strong>
                      <p>{s.output ?? "Not run yet"}</p>
                    </li>
                  ))}
                </ol>
                <div className="row-actions">
                  {r.state === "approval" ? (
                    <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${r.id}/approve`, body: {} })}>
                      Approve the next step
                    </button>
                  ) : null}
                  {r.state === "approval" || r.state === "running" ? (
                    <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${r.id}/cancel`, body: {} })}>
                      Cancel the job
                    </button>
                  ) : null}
                </div>
              </Panel>
            ))}
          </>
        )}
      </Loaded>
    </section>
  );
}
