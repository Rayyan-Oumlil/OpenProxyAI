import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatNumber, formatPercent } from "../../lib/utils";
import { useSend } from "./send";

const PATH = "/api/v1/scoring-policies";

type Policy = { id: string; evaluator_id: string; sample_rate: number; model: string | null; enabled: boolean; scored: number; failed: number };
type Evaluator = { id: string; name: string; type: string };

export function ScoringPanel() {
  const policies = useApi<Policy[]>(PATH);
  const evaluators = useApi<Evaluator[]>("/api/v1/evaluators");
  const send = useSend();
  const [evaluator, setEvaluator] = useState("");
  const [share, setShare] = useState("10");

  // An exact match needs an expected answer, which live traffic does not have.
  const usable = (evaluators.data ?? []).filter((e) => e.type !== "exact");
  const named = (id: string) => evaluators.data?.find((e) => e.id === id)?.name ?? "Evaluator";
  const start = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: PATH, body: { evaluator_id: evaluator, sample_rate: Number(share) / 100 } });
  };

  return (
    <Panel title="Automatic scoring">
      <p className="trace-note">An evaluator grades a sample of captured requests. Payload capture has to be on in Policy, and each judge call counts toward the budget.</p>
      <Loaded query={policies}>
        {(rows) => (
          <ul>
            {rows.map((p) => {
              const name = named(p.evaluator_id);
              return (
                <li key={p.id} className="composer__row">
                  <strong>{name}</strong>
                  <span>
                    {formatPercent(p.sample_rate, 0)} of requests · {formatNumber(p.scored)} graded · {formatNumber(p.failed)} could not be graded
                  </span>
                  <button type="button" aria-label={`${p.enabled ? "Pause" : "Resume"} ${name}`} disabled={send.isPending}
                    onClick={() => send.mutate({ method: "patch", path: `${PATH}/${p.id}`, body: { enabled: !p.enabled } })}>
                    {p.enabled ? "Pause" : "Resume"}
                  </button>
                  <button type="button" aria-label={`Remove ${name}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${PATH}/${p.id}` })}>
                    Remove
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </Loaded>
      <form className="composer__row" onSubmit={start}>
        <label className="inline-control">
          Evaluator
          <select required value={evaluator} onChange={(e) => setEvaluator(e.target.value)}>
            <option value="">Choose an evaluator</option>
            {usable.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        </label>
        <label className="inline-control">
          Share of requests (%)
          <input type="number" required min={1} max={100} value={share} onChange={(e) => setShare(e.target.value)} />
        </label>
        <button type="submit" disabled={send.isPending}>
          Start grading
        </button>
      </form>
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
    </Panel>
  );
}
