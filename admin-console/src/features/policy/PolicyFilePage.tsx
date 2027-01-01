import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { useSend } from "../review/send";

type Rule = {
  id: string;
  effect: "block" | "log";
  roles?: string[];
  teams?: string[];
  agents?: string[];
  models?: string[];
  tools?: string[];
  data_class_at_least?: string;
  time?: { days: string[]; from: string; to: string; match: string; timezone?: string };
};
type Change = { field: string; from: unknown; to: unknown };
type Versions = { versions: { number: number; note: string; by: string | null; created_at: string }[]; current_matches_latest: boolean };
type Named = { id: string; name: string };

const RULES_PATH = "/api/v1/attribute-rules";
const FILE_PATH = "/api/v1/policy-file";
const failure = (error: unknown) => (error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null);
const patterns = (text: string) => text.split(",").map((t) => t.trim()).filter(Boolean);

function describe(rule: Rule, names: Record<string, string>) {
  const named = (ids: string[]) => ids.map((id) => names[id] ?? id).join(", ");
  return [
    rule.roles?.length ? `role ${rule.roles.join(", ")}` : "",
    rule.teams?.length ? `team ${named(rule.teams)}` : "",
    rule.agents?.length ? `agent ${named(rule.agents)}` : "",
    rule.models?.length ? `model ${rule.models.join(", ")}` : "",
    rule.tools?.length ? `tool ${rule.tools.join(", ")}` : "",
    rule.data_class_at_least ? `data ${rule.data_class_at_least} or above` : "",
    rule.time ? `${rule.time.match} ${rule.time.days.join(" ")} ${rule.time.from}–${rule.time.to} ${rule.time.timezone ?? "UTC"}` : "",
  ].filter(Boolean).join(" · ") || "everyone, every request";
}

function Rules() {
  const rules = useApi<{ rules: Rule[] }>(RULES_PATH);
  const teams = useApi<Named[]>("/api/v1/teams");
  const send = useSend();
  const [id, setId] = useState("");
  const [effect, setEffect] = useState<Rule["effect"]>("log");
  const [role, setRole] = useState("");
  const [team, setTeam] = useState("");
  const [models, setModels] = useState("");
  const [tools, setTools] = useState("");
  const [dataClass, setDataClass] = useState("");
  const [hours, setHours] = useState(false);

  const names = Object.fromEntries((teams.data ?? []).map((t) => [t.id, t.name]));
  const save = (next: Rule[], onSuccess?: () => void) => send.mutate({ method: "put", path: RULES_PATH, body: { rules: next } }, { onSuccess });

  const add = (event: FormEvent) => {
    event.preventDefault();
    const rule: Rule = {
      id, effect,
      ...(role ? { roles: [role] } : {}),
      ...(team ? { teams: [team] } : {}),
      ...(models ? { models: patterns(models) } : {}),
      ...(tools ? { tools: patterns(tools) } : {}),
      ...(dataClass ? { data_class_at_least: dataClass } : {}),
      ...(hours ? { time: { days: ["mon", "tue", "wed", "thu", "fri"], from: "07:00", to: "19:00", match: "outside", timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } } : {}),
    };
    save([...(rules.data?.rules ?? []), rule], () => { setId(""); setModels(""); setTools(""); });
  };
  const select = (label: string, value: string, change: (v: string) => void, options: [string, string][]) => (
    <label className="inline-control">
      {label}
      <select value={value} onChange={(e) => change(e.target.value)}>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <Panel title="Attribute rules">
      <p className="trace-note">A rule only adds a restriction, in every enforcement mode. Start with “Only record” to see what it would have stopped.</p>
      {failure(send.error)}
      <Loaded query={rules}>
        {(data) =>
          data.rules.length === 0 ? (
            <p className="trace-note">No rule yet.</p>
          ) : (
            <ul className="stack-form">
              {data.rules.map((rule) => (
                <li key={rule.id} className="composer__row">
                  <strong>{rule.id}</strong>
                  <span>{rule.effect === "block" ? "Blocks" : "Only records"}</span>
                  <span className="trace-note">{describe(rule, names)}</span>
                  <button type="button" aria-label={`Remove ${rule.id}`} disabled={send.isPending} onClick={() => save(data.rules.filter((r) => r.id !== rule.id))}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
      <form className="composer__row" onSubmit={add}>
        <label className="inline-control">
          Rule name
          <input required pattern="[a-z0-9][a-z0-9_\-]{0,59}" title="Lower case letters, digits, - and _" value={id} onChange={(e) => setId(e.target.value)} />
        </label>
        {select("Effect", effect, (v) => setEffect(v as Rule["effect"]), [["log", "Only record"], ["block", "Block"]])}
        {select("Role", role, setRole, [["", "Any"], ["admin", "Admin"], ["member", "Member"]])}
        {select("Team", team, setTeam, [["", "Any"], ...(teams.data ?? []).map((t): [string, string] => [t.id, t.name])])}
        <label className="inline-control">
          Models
          <input value={models} placeholder="openai/*" onChange={(e) => setModels(e.target.value)} />
        </label>
        <label className="inline-control">
          Tools
          <input value={tools} placeholder="server__tool" onChange={(e) => setTools(e.target.value)} />
        </label>
        {select("Data class", dataClass, setDataClass, [["", "Any"], ["internal", "Internal or above"], ["confidential", "Confidential or above"], ["secret", "Secret"]])}
        <label className="inline-control">
          <input type="checkbox" checked={hours} onChange={(e) => setHours(e.target.checked)} />
          Outside working hours only
        </label>
        <button type="submit" disabled={send.isPending || rules.data === undefined}>
          Add rule
        </button>
      </form>
    </Panel>
  );
}

function PolicyFile() {
  const { token } = useAuth();
  const current = useApi<{ document: string }>(FILE_PATH);
  const history = useApi<Versions>(`${FILE_PATH}/versions`);
  const send = useSend();
  const [draft, setDraft] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<{ document: string; changes: Change[] } | null>(null);
  const document = draft ?? current.data?.document ?? "";

  const check = () =>
    send.mutate({ method: "post", path: `${FILE_PATH}/preview`, body: { document } },
      { onSuccess: (found) => setPreview({ document, changes: (found as { changes: Change[] }).changes }) });
  const apply = () =>
    send.mutate({ method: "post", path: `${FILE_PATH}/apply`, body: { document, note } },
      { onSuccess: () => { setDraft(null); setPreview(null); setNote(""); } });
  const restore = async (number: number) => {
    const old = await apiClient.get<{ document: string }>(`${FILE_PATH}/versions/${number}`, token!);
    setDraft(old.document);
    setPreview(null);
  };
  const checked = preview?.document === document;

  return (
    <>
      <Panel title="Policy file">
        <p className="trace-note">Every setting and rule in one file: keep it in your repository, edit it here, check what would change, then apply.</p>
        {failure(send.error ?? current.error)}
        <label className="stack-form">
          Policy as YAML
          <textarea rows={20} spellCheck={false} value={document} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <div className="composer__row">
          <label className="inline-control">
            Note
            <input maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button type="button" disabled={!document || send.isPending} onClick={check}>
            Check changes
          </button>
          <button type="button" disabled={!checked || preview!.changes.length === 0 || send.isPending} onClick={apply}>
            Apply
          </button>
        </div>
        {checked ? (
          preview!.changes.length === 0 ? (
            <p className="trace-note">Nothing would change.</p>
          ) : (
            <ul aria-label="Changes">
              {preview!.changes.map((c) => (
                <li key={c.field}>
                  <strong>{c.field}</strong>: <code>{JSON.stringify(c.from)}</code> → <code>{JSON.stringify(c.to)}</code>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </Panel>
      <Panel title="Versions">
        <Loaded query={history}>
          {(data) =>
            data.versions.length === 0 ? (
              <p className="trace-note">No version yet. The first change you apply from the file keeps one.</p>
            ) : (
              <>
                {data.current_matches_latest ? null : <p className="trace-note">The policy was changed outside the file since the latest version.</p>}
                <ul className="stack-form">
                  {data.versions.map((v) => (
                    <li key={v.number} className="composer__row">
                      <strong>Version {v.number}</strong>
                      <span className="trace-note">{[v.note, v.by, v.created_at.slice(0, 10)].filter(Boolean).join(" · ")}</span>
                      <button type="button" aria-label={`Load version ${v.number}`} onClick={() => restore(v.number)}>
                        Load into the editor
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )
          }
        </Loaded>
      </Panel>
    </>
  );
}

export function PolicyFilePage() {
  return (
    <section className="page-wrap">
      <PageHeader title="Policy as code" description="Rules by who is asking, what the data is and when, and the whole policy as a versioned file." />
      <Rules />
      <PolicyFile />
    </section>
  );
}
