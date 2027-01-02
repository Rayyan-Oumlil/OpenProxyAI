import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { apiFetch } from "../../api/transport";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { useSend } from "../review/send";
import { Approvals } from "./Approvals";
import { Audience, Basics, Knowledge } from "./AssistantFields";
import { NewAssistant } from "./NewAssistant";
import { Problem } from "./Problem";
import { Release } from "./Release";
import { EMPTY, PATH, type Assistant, type Fields } from "./types";

type Team = { id: string; name: string };
type Version = { version: number; note: string; published_by: string; created_at: string };

const STATUS = { draft: "Draft", published: "Published", paused: "Paused" };

function EditForm({ assistant, busy, onSubmit }: { assistant: Assistant; busy: boolean; onSubmit: (fields: Fields) => void }) {
  const [fields, setFields] = useState<Fields>({ ...EMPTY, ...assistant });
  const set = (change: Partial<Fields>) => setFields((now) => ({ ...now, ...change }));
  const send = (event: FormEvent) => {
    event.preventDefault();
    // Only what can be changed: the gateway refuses fields it does not know.
    const { name, instructions, model, team_ids, source_ids, tools, memory } = fields;
    onSubmit({ name, instructions, model, team_ids, source_ids, tools, memory });
  };
  return (
    <form className="stack-form" onSubmit={send}>
      <Basics fields={fields} set={set} />
      <Audience fields={fields} set={set} />
      <Knowledge fields={fields} set={set} />
      <button type="submit" disabled={busy}>
        Save the draft
      </button>
    </form>
  );
}

function Teams({ legend, chosen, onChange }: { legend: string; chosen: string[]; onChange: (ids: string[]) => void }) {
  const teams = useApi<Team[]>("/api/v1/teams");
  return (
    <fieldset>
      <legend>{legend}</legend>
      {teams.data?.map((t) => (
        <label key={t.id} className="check-row">
          <input type="checkbox" checked={chosen.includes(t.id)} onChange={(e) => onChange(e.target.checked ? [...chosen, t.id] : chosen.filter((id) => id !== t.id))} />
          {t.name}
        </label>
      ))}
    </fieldset>
  );
}

function Documents({ assistant, path }: { assistant: Assistant; path: string }) {
  const { token } = useAuth();
  const send = useSend();
  const teams = useApi<Team[]>("/api/v1/teams");
  const [readers, setReaders] = useState<string[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      readers.forEach((id) => body.append("team_ids", id));
      const response = await apiFetch(`${path}/documents`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body });
      if (!response.ok) {
        const answer = (await response.json().catch(() => null)) as { detail?: { detail?: string } } | null;
        throw new Error(answer?.detail?.detail ?? `Upload failed (${response.status})`);
      }
    },
    onSuccess: () => send.mutate({ method: "patch", path, body: {} }),
  });
  const named = (ids: string[]) => ids.map((id) => teams.data?.find((t) => t.id === id)?.name ?? "a team").join(", ");

  return (
    <Panel title="Documents it answers from">
      <Problem error={send.error ?? upload.error} />
      <p className="trace-note">
        {assistant.meaning_search
          ? assistant.waiting > 0
            ? `Found by words and by meaning. ${assistant.waiting} passages are still being prepared for meaning.`
            : "Found by words and by meaning."
          : "Found by the words of the question. Search by meaning is off on this installation."}
      </p>
      <ul className="stack-form">
        {assistant.documents.map((d) => (
          <li key={d} className="row-actions">
            <strong>{d}</strong>
            <span className="trace-note">{assistant.document_access[d] ? `Only ${named(assistant.document_access[d])}` : "Everyone who can use the assistant"}</span>
            <button type="button" aria-label={`Change who can read ${d}`} aria-expanded={editing === d} onClick={() => setEditing(editing === d ? null : d)}>
              Who can read
            </button>
            {editing === d ? (
              <Teams
                legend={`Teams that can be quoted ${d} (none ticked: everyone)`}
                chosen={assistant.document_access[d] ?? []}
                onChange={(team_ids) => send.mutate({ method: "put", path: `${path}/documents/access`, body: { document: d, team_ids } })}
              />
            ) : null}
          </li>
        ))}
      </ul>
      <Teams legend="Who can read the next file (none ticked: everyone, or as before for a file sent again)" chosen={readers} onChange={setReaders} />
      <label className="inline-control">
        Add a text, PDF or Word file
        <input
          type="file"
          accept=".txt,.md,.csv,.pdf,.docx,text/*"
          disabled={upload.isPending}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) upload.mutate(file);
            e.target.value = "";
          }}
        />
      </label>
    </Panel>
  );
}

function TryIt({ id }: { id: string }) {
  const { token } = useAuth();
  const [question, setQuestion] = useState("");
  const ask = useMutation({
    mutationFn: (content: string) => apiClient.post<{ answer: string; sources: string[] }>(`${PATH}/${id}/chat`, { messages: [{ role: "user", content }] }, token!),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    ask.mutate(question.trim());
  };
  return (
    <Panel title="Try the published version">
      <form className="composer__row" onSubmit={submit}>
        <label className="inline-control">
          Question
          <input required maxLength={2000} value={question} onChange={(e) => setQuestion(e.target.value)} />
        </label>
        <button type="submit" disabled={ask.isPending}>
          Ask
        </button>
      </form>
      <Problem error={ask.error} />
      {ask.data ? (
        <>
          <p>{ask.data.answer}</p>
          <p className="trace-note">{ask.data.sources.length ? `Sources: ${ask.data.sources.join(", ")}` : "No document matched."}</p>
        </>
      ) : null}
    </Panel>
  );
}

function History({ assistant, send }: { assistant: Assistant; send: ReturnType<typeof useSend> }) {
  const versions = useApi<Version[]>(`${PATH}/${assistant.id}/versions`);
  return (
    <Panel title="Versions">
      <Loaded query={versions}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="trace-note">Not published yet.</p>
          ) : (
            <ol className="stack-form">
              {rows.map((v) => (
                <li key={v.version} className="row-actions">
                  <strong>Version {v.version}</strong>
                  <span>{v.note}</span>
                  <span className="trace-note">
                    {v.published_by}, {v.created_at.slice(0, 10)}
                  </span>
                  {v.version === assistant.version ? null : (
                    <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${assistant.id}/rollback`, body: { version: v.version } })}>
                      Bring back version {v.version}
                    </button>
                  )}
                </li>
              ))}
            </ol>
          )
        }
      </Loaded>
    </Panel>
  );
}

function Detail({ assistant }: { assistant: Assistant }) {
  const send = useSend();
  const path = `${PATH}/${assistant.id}`;
  const changed = assistant.version > 0 && assistant.instructions !== assistant.live_instructions;

  return (
    <>
      <Problem error={send.error} />
      <Panel title={`${assistant.name}: draft`}>
        {changed ? <p className="trace-note">The draft differs from what people talk to.</p> : null}
        <EditForm assistant={assistant} busy={send.isPending} onSubmit={(body) => send.mutate({ method: "patch", path, body })} />
        <div className="row-actions">
          <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${path}/publish`, body: { note: "" } })}>
            Publish the draft
          </button>
          {assistant.version > 0 ? (
            <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "patch", path, body: { status: assistant.status === "paused" ? "published" : "paused" } })}>
              {assistant.status === "paused" ? "Resume" : "Pause"}
            </button>
          ) : null}
        </div>
      </Panel>
      <Documents assistant={assistant} path={path} />
      {assistant.status === "published" ? <TryIt id={assistant.id} /> : null}
      <Release assistant={assistant} />
      <History assistant={assistant} send={send} />
    </>
  );
}

export function AssistantsPage() {
  const assistants = useApi<Assistant[]>(PATH);
  const [open, setOpen] = useState<string | null>(null);

  return (
    <section className="page-wrap">
      <PageHeader title="Assistants" description="Assistants that answer from your documents, under the same rules, budgets and logs as every other request." />
      <Approvals />
      <Loaded query={assistants}>
        {(rows) => {
          const chosen = rows.find((a) => a.id === open);
          return (
            <>
              <Panel title="Your assistants">
                {rows.length === 0 ? (
                  <p className="trace-note">None yet. Make the first one below.</p>
                ) : (
                  <ul className="stack-form">
                    {rows.map((a) => (
                      <li key={a.id} className="row-actions">
                        <strong>{a.name}</strong>
                        <span>{STATUS[a.status]}</span>
                        <span className="trace-note">{a.version > 0 ? `Version ${a.version}` : "Never published"}</span>
                        <button type="button" aria-label={`Open ${a.name}`} onClick={() => setOpen(a.id)}>
                          Open
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
              {chosen ? <Detail key={chosen.id} assistant={chosen} /> : null}
              <NewAssistant />
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
