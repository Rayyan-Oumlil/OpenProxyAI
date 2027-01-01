import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";
import { ruleBody } from "./CustomRules";

const PATH = "/api/v1/dlp/replays";

type Replay = { id: string; rule: { name: string }; state: string; eligible: number; scanned: number; matched: number; created_at: string };
type Detail = Replay & { by_team: { team: string; matched: number }[]; excerpts: string[] };

// Personal data cannot be replayed: captured text already has it replaced.
const KINDS = { words: "Words or names", regex: "Pattern", secrets: "Secrets and keys" };
type Kind = keyof typeof KINDS;

function Matches({ id }: { id: string }) {
  const detail = useApi<Detail>(`${PATH}/${id}`);
  return (
    <Loaded query={detail}>
      {(d) => (
        <>
          <p>{d.by_team.length ? d.by_team.map((t) => `${t.team}: ${t.matched}`).join(" · ") : "No team matched."}</p>
          <ul className="stack-form">
            {d.excerpts.map((text, i) => (
              <li key={i}>{text}</li>
            ))}
          </ul>
        </>
      )}
    </Loaded>
  );
}

export function ReplayPage() {
  const replays = useApi<Replay[]>(PATH);
  const send = useSend();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<Kind>("words");
  const [value, setValue] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const start = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: PATH, body: { rule: { name: name.trim(), ...ruleBody(kind, value) } } });
  };

  return (
    <section className="page-wrap">
      <PageHeader
        title="Rule replay"
        description="See what a rule would have caught in captured requests before you turn it on. It needs payload capture."
        actions={
          <button type="button" className="btn-outline" onClick={() => { void replays.refetch(); }}>
            Refresh
          </button>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="Try a rule">
        <form className="composer__row" onSubmit={start}>
          <label className="inline-control">
            Name
            <input required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="inline-control">
            Looks for
            <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
              {Object.entries(KINDS).map(([key, text]) => (
                <option key={key} value={key}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          {kind !== "secrets" ? (
            <label className="inline-control">
              {kind === "words" ? "Words, separated by commas" : "Regular expression"}
              <input required value={value} onChange={(e) => setValue(e.target.value)} />
            </label>
          ) : null}
          <button type="submit" disabled={send.isPending}>
            Replay this rule
          </button>
        </form>
      </Panel>
      <Panel title="Replays">
        <Loaded query={replays}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No rule has been replayed yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((r) => (
                  <li key={r.id}>
                    <div className="composer__row">
                      <strong>{r.rule.name}</strong>
                      <span>
                        {r.matched} of {r.scanned} requests would have matched
                      </span>
                      <span className="trace-note">
                        {r.state} · {r.created_at.slice(0, 10)}
                      </span>
                      <button type="button" aria-label={`Show matches for ${r.rule.name}`} aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}>
                        Matches
                      </button>
                    </div>
                    {open === r.id ? <Matches id={r.id} /> : null}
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
