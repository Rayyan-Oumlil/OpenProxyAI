import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useConfirm } from "../../components/ui/ConfirmDialog";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/sources";

type Kind = "folder" | "s3" | "web";
type Source = {
  id: string;
  name: string;
  kind: Kind;
  config: { path?: string; endpoint?: string; bucket?: string; prefix?: string; urls?: string[] };
  team_ids: string[];
  status: "new" | "syncing" | "ok" | "failed";
  error: string | null;
  synced_at: string | null;
  documents: { indexed: number; duplicate: number; held: number; failed: number; low: number; medium: number; high: number };
  sensitive: Record<string, number>;
};
type SourceDocument = {
  id: string;
  name: string;
  status: "indexed" | "duplicate" | "held" | "failed";
  reason: string;
  risk: "low" | "medium" | "high";
  sensitive_types: string[];
  team_ids: string[] | null;
};
type Team = { id: string; name: string };

const KINDS: Record<Kind, string> = { folder: "Folder on the gateway", s3: "S3-compatible storage", web: "Web pages" };
const STATUS = { new: "Not read yet", syncing: "Reading", ok: "Up to date", failed: "Failed" };
const STATE = { indexed: "Indexed", duplicate: "Duplicate", held: "Held back", failed: "Not read" };
const RISK = { low: "Low", medium: "Medium", high: "High" };
const words = (kinds: string[]) => kinds.map((k) => k.replaceAll("_", " ")).join(", ");

const Problem = ({ error }: { error: unknown }) => (error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null);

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

function Field({ label, value, onChange, required = true, type = "text" }: { label: string; value: string; onChange: (v: string) => void; required?: boolean; type?: string }) {
  return (
    <label className="inline-control">
      {label}
      <input type={type} required={required} value={value} autoComplete="off" onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

const EMPTY = { name: "", path: "", endpoint: "", bucket: "", prefix: "", region: "us-east-1", access_key_id: "", secret_access_key: "", urls: "" };

function NewSource() {
  const send = useSend();
  const [kind, setKind] = useState<Kind>("folder");
  const [fields, setFields] = useState(EMPTY);
  const [followLinks, setFollowLinks] = useState(false);
  const [teamIds, setTeamIds] = useState<string[]>([]);
  const set = (name: keyof typeof EMPTY) => (value: string) => setFields((now) => ({ ...now, [name]: value }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const config = {
      folder: { path: fields.path },
      s3: { endpoint: fields.endpoint, bucket: fields.bucket, prefix: fields.prefix, region: fields.region },
      web: { urls: fields.urls.split(/\s+/).filter(Boolean), follow_links: followLinks },
    }[kind];
    const secret = kind === "s3" ? { access_key_id: fields.access_key_id, secret_access_key: fields.secret_access_key } : {};
    send.mutate(
      { method: "post", path: PATH, body: { name: fields.name.trim(), kind, config, secret, team_ids: teamIds } },
      {
        onSuccess: () => {
          setFields(EMPTY);
          setTeamIds([]);
        },
      },
    );
  };

  return (
    <form className="stack-form" onSubmit={submit}>
      <Problem error={send.error} />
      <Field label="Name" value={fields.name} onChange={set("name")} />
      <label className="inline-control">
        Read from
        <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          {Object.entries(KINDS).map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      </label>
      {kind === "folder" ? <Field label="Folder, inside your organization's folder (empty: all of it)" value={fields.path} onChange={set("path")} required={false} /> : null}
      {kind === "s3" ? (
        <>
          <Field label="Endpoint (https address of the storage)" value={fields.endpoint} onChange={set("endpoint")} />
          <Field label="Bucket" value={fields.bucket} onChange={set("bucket")} />
          <Field label="Only keys starting with" value={fields.prefix} onChange={set("prefix")} required={false} />
          <Field label="Region" value={fields.region} onChange={set("region")} />
          <Field label="Access key id (a read-only key is enough)" value={fields.access_key_id} onChange={set("access_key_id")} />
          <Field label="Secret access key" type="password" value={fields.secret_access_key} onChange={set("secret_access_key")} />
        </>
      ) : null}
      {kind === "web" ? (
        <>
          <label className="inline-control">
            Addresses, one per line
            <textarea required rows={3} value={fields.urls} onChange={(e) => set("urls")(e.target.value)} />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={followLinks} onChange={(e) => setFollowLinks(e.target.checked)} />
            Also read the pages they link to, on the same site and below the same path
          </label>
        </>
      ) : null}
      <Teams legend="Who can be quoted from it (none ticked: everyone)" chosen={teamIds} onChange={setTeamIds} />
      <button type="submit" disabled={send.isPending}>
        Add source
      </button>
    </form>
  );
}

function Documents({ source }: { source: Source }) {
  const documents = useApi<SourceDocument[]>(`${PATH}/${source.id}/documents`);
  const teams = useApi<Team[]>("/api/v1/teams");
  const send = useSend();
  const [editing, setEditing] = useState<string | null>(null);
  const named = (ids: string[]) => ids.map((id) => teams.data?.find((t) => t.id === id)?.name ?? "a team").join(", ");
  const readers = (d: SourceDocument) => {
    const ids = d.team_ids ?? source.team_ids;
    return ids.length ? `Only ${named(ids)}` : "Everyone";
  };
  const access = (id: string, team_ids: string[] | null) => send.mutate({ method: "put", path: `${PATH}/${source.id}/documents/${id}/access`, body: { team_ids } });

  return (
    <Panel title={`${source.name}: documents`}>
      <Problem error={send.error} />
      <Loaded query={documents}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="trace-note">Nothing read yet.</p>
          ) : (
            <ul className="stack-form">
              {rows.map((d) => (
                <li key={d.id} className="row-actions">
                  <strong>{d.name}</strong>
                  <span>{STATE[d.status]}</span>
                  <span>{RISK[d.risk]} risk</span>
                  <span className="trace-note">{[words(d.sensitive_types), d.reason, readers(d)].filter(Boolean).join(" · ")}</span>
                  <button type="button" aria-label={`Change who can read ${d.name}`} aria-expanded={editing === d.id} onClick={() => setEditing(editing === d.id ? null : d.id)}>
                    Who can read
                  </button>
                  {editing === d.id ? (
                    <>
                      <Teams legend={`Teams that can be quoted ${d.name} (none ticked: everyone)`} chosen={d.team_ids ?? source.team_ids} onChange={(ids) => access(d.id, ids)} />
                      {d.team_ids !== null ? (
                        <button type="button" onClick={() => access(d.id, null)}>
                          Same as the source
                        </button>
                      ) : null}
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </Panel>
  );
}

function Detail({ source }: { source: Source }) {
  const send = useSend();
  const confirm = useConfirm();
  const path = `${PATH}/${source.id}`;
  const found = Object.entries(source.sensitive).sort((a, b) => b[1] - a[1]);

  async function remove() {
    const ok = await confirm({ title: "Remove this source?", description: `What was read from ${source.name} is forgotten. The files themselves are not touched.`, confirmLabel: "Remove source", destructive: true });
    if (ok) send.mutate({ method: "delete", path });
  }

  return (
    <>
      <Panel title={source.name}>
        <Problem error={send.error} />
        {source.error ? <p role="alert">{source.error}</p> : null}
        <dl className="facts">
          <div>
            <dt>Risk</dt>
            <dd>
              {source.documents.high} high, {source.documents.medium} medium, {source.documents.low} low
            </dd>
          </div>
          <div>
            <dt>Sensitive data found</dt>
            <dd>{found.length ? found.map(([kind, count]) => `${words([kind])} in ${count}`).join(", ") : "None"}</dd>
          </div>
        </dl>
        <Teams legend="Who can be quoted from it (none ticked: everyone)" chosen={source.team_ids} onChange={(team_ids) => send.mutate({ method: "patch", path, body: { team_ids } })} />
        <div className="row-actions">
          <button type="button" disabled={send.isPending || source.status === "syncing"} onClick={() => send.mutate({ method: "post", path: `${path}/sync`, body: {} })}>
            Read what changed
          </button>
          <button type="button" disabled={send.isPending || source.status === "syncing"} onClick={() => send.mutate({ method: "post", path: `${path}/sync`, body: { full: true } })}>
            Check everything again
          </button>
          <button type="button" disabled={send.isPending} onClick={() => void remove()}>
            Remove
          </button>
        </div>
      </Panel>
      <Documents source={source} />
    </>
  );
}

export function SourcesPage() {
  const sources = useApi<Source[]>(PATH);
  const [open, setOpen] = useState<string | null>(null);

  return (
    <section className="page-wrap">
      <PageHeader title="Knowledge sources" description="Read documents from where they are, see what is sensitive in them, and say which teams each may be quoted to." />
      <Loaded query={sources}>
        {(rows) => {
          const chosen = rows.find((s) => s.id === open);
          return (
            <>
              <Panel title="Your sources">
                {rows.length === 0 ? (
                  <p className="trace-note">None yet. Add the first one below.</p>
                ) : (
                  <ul className="stack-form">
                    {rows.map((s) => (
                      <li key={s.id} className="row-actions">
                        <strong>{s.name}</strong>
                        <span>{KINDS[s.kind]}</span>
                        <span>{STATUS[s.status]}</span>
                        <span className="trace-note">
                          {s.documents.indexed} indexed, {s.documents.duplicate} duplicate, {s.documents.held} held back, {s.documents.failed} not read
                          {s.synced_at ? `, last read ${s.synced_at.slice(0, 10)}` : ""}
                        </span>
                        <button type="button" aria-label={`Open ${s.name}`} onClick={() => setOpen(s.id)}>
                          Open
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
              {chosen ? <Detail key={chosen.id} source={chosen} /> : null}
              <Panel title="New source">
                <NewSource />
              </Panel>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
