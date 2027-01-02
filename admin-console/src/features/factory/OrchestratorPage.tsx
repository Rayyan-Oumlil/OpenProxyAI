import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/orchestrations";

type Step = { name: string; needs_approval: boolean; state: "waiting" | "done" | "skipped"; output: string | null; delegated_to?: string | null };
type Run = { id: string; task: string; state: "running" | "approval" | "action" | "done" | "failed" | "over_budget" | "cancelled"; steps: Step[]; budget_usd: number; spent_usd: number; error: string | null };
type Chosen = { assistant_id: string; needs_approval: boolean; when?: string; retries?: number; delegate_to?: string[] };

const STATES = { running: "Running", approval: "Waiting for approval", action: "Waiting for a tool call to be approved", done: "Done", failed: "Failed", over_budget: "Stopped at its budget", cancelled: "Cancelled" };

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
  const change = (index: number, values: Partial<Chosen>) => setSteps(steps.map((x, j) => (j === index ? { ...x, ...values } : x)));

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
                <input type="checkbox" checked={s.needs_approval} onChange={(e) => change(i, { needs_approval: e.target.checked })} />
                Ask me before this step
              </label>
              {i > 0 ? (
                <label className="inline-control">
                  Only if the answer before says
                  <input maxLength={200} aria-label={`Condition of step ${i + 1}`} value={s.when ?? ""} onChange={(e) => change(i, { when: e.target.value || undefined })} />
                </label>
              ) : null}
              <label className="inline-control">
                Retries
                <select aria-label={`Retries of step ${i + 1}`} value={s.retries ?? 0} onChange={(e) => change(i, { retries: Number(e.target.value) || undefined })}>
                  {[0, 1, 2, 3].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend>It may hand the step to</legend>
                {published
                  .filter((a) => a.id !== s.assistant_id)
                  .map((a) => {
                    const chosen = s.delegate_to ?? [];
                    return (
                      <label key={a.id} className="check-row">
                        <input
                          type="checkbox"
                          aria-label={`Step ${i + 1} may hand to ${a.name}`}
                          checked={chosen.includes(a.id)}
                          onChange={(e) => {
                            const next = e.target.checked ? [...chosen, a.id] : chosen.filter((id) => id !== a.id);
                            change(i, { delegate_to: next.length ? next : undefined });
                          }}
                        />
                        {a.name}
                      </label>
                    );
                  })}
              </fieldset>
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
                      {s.delegated_to ? <span className="trace-note"> handed to {s.delegated_to}</span> : null}
                      <p>{s.state === "skipped" ? "Skipped" : (s.output ?? "Not run yet")}</p>
                    </li>
                  ))}
                </ol>
                <div className="row-actions">
                  {r.state === "approval" ? (
                    <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${r.id}/approve`, body: {} })}>
                      Approve the next step
                    </button>
                  ) : null}
                  {r.state === "failed" ? (
                    <>
                      <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${r.id}/retry`, body: {} })}>
                        Try the step again
                      </button>
                      <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${r.id}/skip`, body: {} })}>
                        Skip the step
                      </button>
                    </>
                  ) : null}
                  {r.state === "approval" || r.state === "running" || r.state === "action" ? (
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
