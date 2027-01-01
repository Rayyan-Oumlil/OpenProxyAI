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

const PATH = "/api/v1/assistants";

type Assistant = {
  id: string;
  name: string;
  instructions: string;
  model: string;
  team_ids: string[];
  source_ids: string[];
  status: "draft" | "published" | "paused";
  version: number;
  live_instructions: string | null;
  documents: string[];
  document_access: Record<string, string[]>;
  meaning_search: boolean;
  waiting: number;
};
type Team = { id: string; name: string };
type Version = { version: number; note: string; published_by: string; created_at: string };
type Fields = { name: string; instructions: string; model: string; team_ids: string[]; source_ids: string[] };

const STATUS = { draft: "Draft", published: "Published", paused: "Paused" };
const EMPTY: Fields = { name: "", instructions: "", model: "", team_ids: [], source_ids: [] };

const Problem = ({ error }: { error: unknown }) => (error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null);

function Form({ start, submit, busy, onSubmit }: { start: Fields; submit: string; busy: boolean; onSubmit: (fields: Fields) => void }) {
  const [fields, setFields] = useState(start);
  const teams = useApi<Team[]>("/api/v1/teams");
  const models = useApi<{ models: string[] }>("/api/v1/playground/models");
  const sources = useApi<{ id: string; name: string }[]>("/api/v1/sources");
  const set = (change: Partial<Fields>) => setFields((now) => ({ ...now, ...change }));
  const send = (event: FormEvent) => {
    event.preventDefault();
    // Only what can be changed: `start` may be a whole assistant, and the gateway refuses fields it does not know.
    const { name, instructions, model, team_ids, source_ids } = fields;
    onSubmit({ name, instructions, model, team_ids, source_ids });
  };
  return (
    <form className="stack-form" onSubmit={send}>
      <label className="inline-control">
        Name
        <input required maxLength={120} value={fields.name} onChange={(e) => set({ name: e.target.value })} />
      </label>
      <label className="inline-control">
        Instructions
        <textarea required rows={5} maxLength={20000} value={fields.instructions} onChange={(e) => set({ instructions: e.target.value })} />
      </label>
      <label className="inline-control">
        Model
        <input required list="assistant-models" value={fields.model} onChange={(e) => set({ model: e.target.value })} />
        <datalist id="assistant-models">
          {models.data?.models.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </label>
      <fieldset>
        <legend>Who can use it (none ticked: everyone)</legend>
        {teams.data?.map((t) => (
          <label key={t.id} className="check-row">
            <input
              type="checkbox"
              checked={fields.team_ids.includes(t.id)}
              onChange={(e) => set({ team_ids: e.target.checked ? [...fields.team_ids, t.id] : fields.team_ids.filter((id) => id !== t.id) })}
            />
            {t.name}
          </label>
        ))}
      </fieldset>
      {sources.data?.length ? (
        <fieldset>
          <legend>Knowledge sources it answers from</legend>
          {sources.data.map((s) => (
            <label key={s.id} className="check-row">
              <input
                type="checkbox"
                checked={fields.source_ids.includes(s.id)}
                onChange={(e) => set({ source_ids: e.target.checked ? [...fields.source_ids, s.id] : fields.source_ids.filter((id) => id !== s.id) })}
              />
              {s.name}
            </label>
          ))}
        </fieldset>
      ) : null}
      <button type="submit" disabled={busy}>
        {submit}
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
        <Form start={assistant} submit="Save the draft" busy={send.isPending} onSubmit={(body) => send.mutate({ method: "patch", path, body })} />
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
      <History assistant={assistant} send={send} />
    </>
  );
}

export function AssistantsPage() {
  const assistants = useApi<Assistant[]>(PATH);
  const create = useSend();
  const [open, setOpen] = useState<string | null>(null);
  const [made, setMade] = useState(0);

  return (
    <section className="page-wrap">
      <PageHeader title="Assistants" description="Assistants that answer from your documents, under the same rules, budgets and logs as every other request." />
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
              <Panel title="New assistant">
                <Problem error={create.error} />
                <Form
                  key={made}
                  start={EMPTY}
                  submit="Create"
                  busy={create.isPending}
                  onSubmit={(body) => create.mutate({ method: "post", path: PATH, body }, { onSuccess: () => setMade((n) => n + 1) })}
                />
              </Panel>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
