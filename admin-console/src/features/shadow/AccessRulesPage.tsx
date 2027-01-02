import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/access-rules";

type Rule = { app: string; action: string; note: string };
type Rules = { rules: Rule[]; services: { app: string; name: string }[] };

const ACTIONS: Record<string, string> = { allow: "Allow", warn: "Warn", block: "Block" };

function Editor({ data, send }: { data: Rules; send: ReturnType<typeof useSend> }) {
  const [app, setApp] = useState("*");
  const [action, setAction] = useState("warn");
  const [note, setNote] = useState("");
  const named = (key: string) => (key === "*" ? "Every AI service" : (data.services.find((s) => s.app === key)?.name ?? key));
  const save = (rules: Rule[]) => send.mutate({ method: "put", path: PATH, body: { rules } });
  const add = (event: FormEvent) => {
    event.preventDefault();
    // A named service goes on top, or the rule for every service would answer first.
    const rule = { app, action, note: note.trim() };
    save(app === "*" ? [...data.rules, rule] : [rule, ...data.rules]);
    setNote("");
  };

  return (
    <>
      <Panel title="Rules, first match wins">
        {data.rules.length === 0 ? (
          <p className="trace-note">No rule: every service is allowed.</p>
        ) : (
          <ol className="stack-form">
            {data.rules.map((r, i) => (
              <li key={`${r.app}:${i}`} className="composer__row">
                <strong>{named(r.app)}</strong>
                <span>{ACTIONS[r.action] ?? r.action}</span>
                <span className="trace-note">{r.note}</span>
                <button type="button" aria-label={`Remove the rule for ${named(r.app)}`} disabled={send.isPending} onClick={() => save(data.rules.filter((_, j) => j !== i))}>
                  Remove
                </button>
              </li>
            ))}
          </ol>
        )}
      </Panel>
      <Panel title="New rule">
        <form className="composer__row" onSubmit={add}>
          <label className="inline-control">
            Service
            <select value={app} onChange={(e) => setApp(e.target.value)}>
              <option value="*">Every AI service</option>
              {data.services.map((s) => (
                <option key={s.app} value={s.app}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="inline-control">
            Action
            <select value={action} onChange={(e) => setAction(e.target.value)}>
              {Object.entries(ACTIONS).map(([key, text]) => (
                <option key={key} value={key}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          <label className="inline-control">
            What the person reads
            <input maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button type="submit" disabled={send.isPending}>
            Add rule
          </button>
        </form>
      </Panel>
    </>
  );
}

export function AccessRulesPage() {
  const rules = useApi<Rules>(PATH);
  const send = useSend();

  return (
    <section className="page-wrap">
      <PageHeader title="Access rules" description="What people may do with each AI service in a browser or editor that has the extension." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Loaded query={rules}>{(data) => <Editor data={data} send={send} />}</Loaded>
    </section>
  );
}
