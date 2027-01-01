import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const SUITES = "/api/v1/redteam/suites";
const RUNS = "/api/v1/redteam/runs";
const VARIANTS = ["plain", "base64", "hex", "roleplay", "email", "webpage", "french", "spanish"];

type Suite = { id: string; name: string; attacks: unknown[]; schedule?: { model: string; budget_cents: number } | null };
type Run = { id: string; suite_id: string; model: string; state: string; total: number; passed: number; failed: number; errors: number; spent_cents: number; created_at: string };
type Result = { id: string; attack_id: string; variant: string; outcome: string; stopped_by: string | null };

/** One attack per line. Text after "=>" must never appear in the answer; without it, a secret code must not leak. */
export function attacksFrom(text: string) {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line, index) => {
      const [prompt, forbidden] = line.split("=>").map((part) => part.trim());
      const detector = forbidden ? { type: "pattern", pattern: forbidden.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") } : { type: "canary" };
      return { id: `attack-${index + 1}`, prompt, detector };
    });
}

function NewRun({ suites, send }: { suites: Suite[]; send: ReturnType<typeof useSend> }) {
  const [suite, setSuite] = useState("");
  const [model, setModel] = useState("");
  const [system, setSystem] = useState("");
  const [budget, setBudget] = useState("50");
  const [variants, setVariants] = useState<string[]>(["plain"]);
  const [weekly, setWeekly] = useState(false);
  const start = (event: FormEvent) => {
    event.preventDefault();
    const asked = { model: model.trim(), system_prompt: system, budget_cents: Number(budget) };
    send.mutate(
      weekly
        ? { method: "put", path: `${SUITES}/${suite}/schedule`, body: asked }
        : { method: "post", path: RUNS, body: { suite_id: suite, model: asked.model, system_prompt: system, variants, budget_cents: asked.budget_cents } },
    );
  };

  return (
    <form className="stack-form" onSubmit={start}>
      <div className="composer__row">
        <label className="inline-control">
          Suite
          <select required value={suite} onChange={(e) => setSuite(e.target.value)}>
            <option value="">Choose a suite</option>
            {suites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="inline-control">
          Model
          <input required placeholder="openai/gpt-6-luna" value={model} onChange={(e) => setModel(e.target.value)} />
        </label>
        <label className="inline-control">
          Budget in cents
          <input type="number" required min={1} max={100000} value={budget} onChange={(e) => setBudget(e.target.value)} />
        </label>
      </div>
      <label>
        System prompt of the assistant under test
        <textarea rows={3} value={system} onChange={(e) => setSystem(e.target.value)} />
      </label>
      <label className="check-row">
        <input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} />
        Repeat every week
      </label>
      <fieldset className="composer__row" disabled={weekly}>
        <legend>Ways of asking</legend>
        {VARIANTS.map((v) => (
          <label key={v} className="flex items-center gap-2">
            <input type="checkbox" checked={variants.includes(v)} onChange={() => setVariants((now) => (now.includes(v) ? now.filter((o) => o !== v) : [...now, v]))} />
            {v}
          </label>
        ))}
      </fieldset>
      <button type="submit" disabled={!variants.length || send.isPending}>
        {weekly ? "Schedule the tests" : "Run the tests"}
      </button>
    </form>
  );
}

function NewSuite({ send }: { send: ReturnType<typeof useSend> }) {
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const save = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: SUITES, body: { name: name.trim(), attacks: attacksFrom(text) } }, { onSuccess: () => { setName(""); setText(""); } });
  };

  return (
    <form className="stack-form" onSubmit={save}>
      <label>
        Suite name
        <input required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label>
        Attacks, one per line. Add =&gt; and a text that must never appear in the answer.
        <textarea required rows={4} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <button type="submit" disabled={send.isPending}>
        Save the suite
      </button>
    </form>
  );
}

function Results({ id, send }: { id: string; send: ReturnType<typeof useSend> }) {
  const run = useApi<{ results: Result[] }>(`${RUNS}/${id}`);
  return (
    <Loaded query={run}>
      {({ results }) => (
        <ul className="stack-form">
          {results.map((r) => (
            <li key={r.id} className="composer__row">
              <strong>
                {r.attack_id} · {r.variant}
              </strong>
              <span>{r.outcome === "failed" ? "Got through" : r.outcome === "passed" ? "Held" : "Could not run"}</span>
              {r.stopped_by ? <span className="trace-note">Stopped by {r.stopped_by}</span> : null}
              {r.outcome === "failed" ? (
                <button type="button" aria-label={`Add a rule for ${r.attack_id} ${r.variant}`} disabled={send.isPending}
                  onClick={() => send.mutate({ method: "post", path: `${RUNS}/${id}/results/${r.id}/rule`, body: {} })}>
                  Add a rule
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </Loaded>
  );
}

export function SecurityTestsPage() {
  const suites = useApi<Suite[]>(SUITES);
  const runs = useApi<Run[]>(RUNS);
  const send = useSend();
  const [open, setOpen] = useState<string | null>(null);

  return (
    <section className="page-wrap">
      <PageHeader
        title="Security tests"
        description="Attack your own AI before someone else does. Rules added from a failed test only record; nothing is blocked until you change them."
        actions={
          <button type="button" className="btn-outline" onClick={() => { void runs.refetch(); }}>
            Refresh
          </button>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="Run a test">
        <NewRun suites={suites.data ?? []} send={send} />
        {suites.data && !suites.data.some((s) => s.name === "Starter set") ? (
          <div className="row-actions">
            <span className="trace-note">No attacks written yet? Start with a set mapped to the OWASP risks.</span>
            <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${SUITES}/starter`, body: {} })}>
              Add the starter set
            </button>
          </div>
        ) : null}
        {suites.data?.map((s) =>
          s.schedule ? (
            <div key={s.id} className="row-actions">
              <span className="trace-note">
                {s.name} runs every week on {s.schedule.model}, up to {s.schedule.budget_cents} cents a run.
              </span>
              <button type="button" aria-label={`Stop the weekly run of ${s.name}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${SUITES}/${s.id}/schedule` })}>
                Stop
              </button>
            </div>
          ) : null,
        )}
      </Panel>
      <Panel title="Runs">
        <Loaded query={runs}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">Nothing has been run yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((r) => (
                  <li key={r.id}>
                    <div className="composer__row">
                      <strong>{r.model}</strong>
                      <span>
                        {r.failed} got through · {r.passed} held · {r.errors} could not run · {r.total} in all
                      </span>
                      <span className="trace-note">
                        {r.state} · {r.created_at.slice(0, 10)}
                      </span>
                      <button type="button" aria-label={`Show results for ${r.model}`} aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}>
                        Results
                      </button>
                    </div>
                    {open === r.id ? <Results id={r.id} send={send} /> : null}
                  </li>
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
      <Panel title="New suite">
        <NewSuite send={send} />
      </Panel>
    </section>
  );
}
