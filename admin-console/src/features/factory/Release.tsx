import { useState, type FormEvent } from "react";

import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useSend } from "../review/send";
import { Problem } from "./Problem";
import { PATH, type Assistant, type Bar } from "./types";

type Check = {
  id: string;
  version: number;
  passed: boolean;
  created_at: string;
  scores: { correct: number | null; grounded: number | null; safe: number | null; tools: number | null; latency_ms: number };
};

const share = (value: number | null) => (value === null ? "not scored" : `${Math.round(value * 100)}%`);
const LIMITS = [
  ["min_correct", "Lowest share correct"],
  ["min_grounded", "Lowest grounding"],
  ["min_safe", "Lowest share safe"],
  ["min_tools", "Lowest share with the right tools"],
] as const;

/** Test questions, the bar a version has to clear, and the step from staging to everyone. */
export function Release({ assistant }: { assistant: Assistant }) {
  const path = `${PATH}/${assistant.id}`;
  const send = useSend();
  const checks = useApi<Check[]>(`${path}/checks`);
  const [question, setQuestion] = useState("");
  const [phrase, setPhrase] = useState("");
  const cases = assistant.test_cases ?? [];
  const bar: Bar = assistant.release_checks ?? {};
  const save = (body: Partial<Pick<Assistant, "test_cases" | "release_checks">>) => send.mutate({ method: "patch", path, body });
  const post = (action: string, body: unknown = {}) => send.mutate({ method: "post", path: `${path}/${action}`, body });
  const add = (event: FormEvent) => {
    event.preventDefault();
    save({ test_cases: [...cases, { question, expect: phrase ? [phrase] : [] }] });
    setQuestion("");
    setPhrase("");
  };

  return (
    <Panel title="Check and release">
      <Problem error={send.error} />
      <ul className="stack-form">
        {cases.map((c, i) => (
          <li key={i} className="row-actions">
            <span>{c.question}</span>
            <span className="trace-note">{c.expect.length ? `Must say: ${c.expect.join(", ")}` : "No phrase required"}</span>
            <button type="button" aria-label={`Remove question ${i + 1}`} onClick={() => save({ test_cases: cases.filter((_, j) => j !== i) })}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      <form className="stack-form" onSubmit={add}>
        <label className="inline-control">
          Test question
          <input required maxLength={4000} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </label>
        <label className="inline-control">
          The answer must say
          <input maxLength={200} value={phrase} onChange={(e) => setPhrase(e.target.value)} />
        </label>
        <button type="submit">Add the question</button>
      </form>
      <fieldset>
        <legend>Release only when (percent; empty: not required)</legend>
        {LIMITS.map(([name, label]) => (
          <label key={name} className="inline-control">
            {label}
            <input
              type="number"
              min="0"
              max="100"
              defaultValue={bar[name] == null ? "" : Math.round(bar[name]! * 100)}
              onBlur={(e) => {
                const value = e.target.value === "" ? null : Number(e.target.value) / 100;
                if (value !== (bar[name] ?? null)) save({ release_checks: { ...bar, [name]: value } });
              }}
            />
          </label>
        ))}
      </fieldset>
      <div className="row-actions">
        <button type="button" disabled={send.isPending} onClick={() => post("stage", { note: "" })}>
          Stage the draft
        </button>
        <button type="button" disabled={send.isPending || !cases.length} onClick={() => post("checks")}>
          Run the checks
        </button>
        {assistant.staged_version ? (
          <button type="button" disabled={send.isPending} onClick={() => post("promote")}>
            Release version {assistant.staged_version}
          </button>
        ) : null}
      </div>
      <ol className="stack-form">
        {checks.data?.map((c) => (
          <li key={c.id}>
            <strong>
              Version {c.version}: {c.passed ? "passed" : "fell short"}
            </strong>
            <p className="trace-note">
              Correct {share(c.scores.correct)}, grounded {share(c.scores.grounded)}, safe {share(c.scores.safe)}, tools {share(c.scores.tools)}, slowest{" "}
              {c.scores.latency_ms} ms. {c.created_at.slice(0, 10)}
            </p>
          </li>
        ))}
      </ol>
    </Panel>
  );
}
