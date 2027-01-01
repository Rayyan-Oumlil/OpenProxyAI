import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { apiClient } from "../../api/client";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { useSend } from "../review/send";
import { CASES_PATH, describeAlert, moment, type Alert } from "./types";

type Case = { id: string; title: string; severity: string; state: string; opened_at: string; alerts: number };
type Detail = Case & {
  detections: Alert[];
  events: { at: string; actor: string; text: string }[];
  timeline: { at: string; what: string; outcome: string; detail: string }[];
};

const RESPONSES = {
  api_key: { action: "revoke_key", label: "Revoke the key" },
  agent: { action: "pause_agent", label: "Pause the agent" },
} as const;

function download(name: string, data: unknown) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  URL.revokeObjectURL(url);
}

function OpenCase({ id }: { id: string }) {
  const detail = useApi<Detail>(`${CASES_PATH}/${id}`);
  const send = useSend();
  const [note, setNote] = useState("");
  const { token } = useAuth();
  const path = `${CASES_PATH}/${id}`;
  const addNote = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: `${path}/events`, body: { text: note.trim() } }, { onSuccess: () => setNote("") });
  };

  return (
    <Loaded query={detail}>
      {(c) => {
        // One button per subject, however many alerts named it.
        const subjects = [...new Map(c.detections.map((d) => [d.subject_id, d])).values()];
        const closed = c.state === "closed";
        return (
          <>
            {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
            <Panel title={c.title}>
              <div className="row-actions">
                {subjects.map((d) => {
                  const response = d.subject_type === "user" ? null : RESPONSES[d.subject_type];
                  return response ? (
                    <button key={d.subject_id} type="button" aria-label={`${response.label} ${d.subject_name}`} disabled={send.isPending}
                      onClick={() => send.mutate({ method: "post", path: `${path}/respond`, body: { action: response.action, subject_id: d.subject_id } })}>
                      {response.label}
                    </button>
                  ) : null;
                })}
                <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "patch", path, body: { state: closed ? "investigating" : "closed" } })}>
                  {closed ? "Reopen case" : "Close case"}
                </button>
                <button type="button" className="btn-outline" onClick={() => { void apiClient.get(`${path}/export`, token!).then((sealed) => download(`case-${c.id}.json`, sealed)); }}>
                  Export
                </button>
              </div>
              <ul className="stack-form">
                {c.detections.map((d) => (
                  <li key={d.id}>
                    {describeAlert(d)} · {d.subject_name}
                  </li>
                ))}
              </ul>
            </Panel>
            <Panel title="What was done">
              <ul className="stack-form">
                {c.events.map((e, i) => (
                  <li key={i}>
                    {moment(e.at)} · {e.text} · {e.actor}
                  </li>
                ))}
              </ul>
              <form className="composer__row" onSubmit={addNote}>
                <label className="inline-control">
                  Note
                  <input required maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
                </label>
                <button type="submit" disabled={send.isPending}>
                  Add
                </button>
              </form>
            </Panel>
            <Panel title="Replay: an hour around the alerts">
              {c.timeline.length === 0 ? (
                <p className="trace-note">Nothing recorded.</p>
              ) : (
                <ul className="stack-form">
                  {c.timeline.map((m, i) => (
                    <li key={i}>
                      {moment(m.at)} · {m.what === "tool" ? "Tool call" : "Request"} · {m.outcome} · {m.detail}
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </>
        );
      }}
    </Loaded>
  );
}

export function CasesPage() {
  const { id } = useParams();
  const cases = useApi<Case[]>(CASES_PATH);

  return (
    <section className="page-wrap">
      <PageHeader
        title="Cases"
        description="Investigations your team is working on."
        actions={
          <Link to="/p/aidr" className="btn-link">
            Alerts
          </Link>
        }
      />
      {id ? <OpenCase id={id} /> : null}
      <Panel title="All cases">
        <Loaded query={cases}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No case yet. Open one from an alert.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((c) => (
                  <li key={c.id} className="composer__row">
                    <Link to={`/cases/${c.id}`}>{c.title}</Link>
                    <span className="trace-note">
                      {c.severity} · {c.state} · {c.alerts} {c.alerts === 1 ? "alert" : "alerts"} · {moment(c.opened_at)}
                    </span>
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
