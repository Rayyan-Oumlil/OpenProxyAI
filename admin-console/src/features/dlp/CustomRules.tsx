import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { apiFetch } from "../../api/transport";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { useApi } from "../../components/screen/useApi";
import { useConfirm } from "../../components/ui/ConfirmDialog";
import type { Column } from "../../components/ui/DataTable";
import { useAuth } from "../../state/AuthContext";

export const DLP_RULES_PATH = "/api/v1/dlp/rules";

const KINDS = { words: "Words or names", regex: "Pattern", secrets: "Secrets and keys", pii: "Personal data", names: "Names of people", health: "Health data about a person", documents: "Copies of documents" };
const ACTIONS = { monitor: "Record", warn: "Warn", mask: "Mask", block: "Block" };
const DIRECTIONS = { prompts: "Prompts", answers: "Answers", both: "Both" };

type Kind = keyof typeof KINDS;
export type DlpRule = {
  id: string;
  name: string;
  kind: "words" | "regex" | "builtin" | "documents";
  config: { words?: string[]; pattern?: string; detector?: "pii" | "secrets" | "names" | "health"; documents?: string[]; match_reworded?: boolean; reworded_documents?: string[] };
  applies_to: keyof typeof DIRECTIONS;
  action: keyof typeof ACTIONS;
  enabled: boolean;
  in_browser?: boolean;
};

function covers({ kind, config }: DlpRule): string {
  if (kind === "words") return `${config.words?.length ?? 0} words or names`;
  if (kind === "regex") return `Pattern ${config.pattern}`;
  if (kind === "documents") {
    const count = config.documents?.length ?? 0;
    const exact = `${count} protected ${count === 1 ? "document" : "documents"}`;
    return config.match_reworded ? `${exact}, ${config.reworded_documents?.length ?? 0} also matched when reworded` : exact;
  }
  return KINDS[config.detector ?? "pii"];
}

export function ruleBody(kind: Kind, value: string) {
  if (kind === "words") return { kind, config: { words: value.split(",").map((w) => w.trim()).filter(Boolean) } };
  if (kind === "regex") return { kind, config: { pattern: value } };
  if (kind === "documents") return { kind, config: {} };
  return { kind: "builtin", config: { detector: kind } };
}

function Choice({ label, value, options, onChange }: { label: string; value: string; options: Record<string, string>; onChange: (value: string) => void }) {
  return (
    <label className="inline-control">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function NewRule({ onSaved }: { onSaved: () => void }) {
  const { token } = useAuth();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<Kind>("words");
  const [value, setValue] = useState("");
  const [action, setAction] = useState<DlpRule["action"]>("monitor");
  const [appliesTo, setAppliesTo] = useState<DlpRule["applies_to"]>("prompts");
  const [reworded, setReworded] = useState(false);
  const needsValue = kind === "words" || kind === "regex";

  const save = useMutation({
    mutationFn: () => {
      const rule = ruleBody(kind, value);
      const config = kind === "documents" && reworded ? { match_reworded: true } : rule.config;
      return apiClient.post(DLP_RULES_PATH, { name: name.trim(), ...rule, config, action, applies_to: appliesTo }, token!);
    },
    onSuccess: () => {
      setName("");
      setValue("");
      onSaved();
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (name.trim()) save.mutate();
  };

  return (
    <form className="composer__row" onSubmit={submit}>
      <label className="inline-control">
        Name
        <input value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} />
      </label>
      <Choice label="Looks for" value={kind} options={KINDS} onChange={(v) => setKind(v as Kind)} />
      {needsValue ? (
        <label className="inline-control">
          {kind === "words" ? "Words, separated by commas" : "Regular expression"}
          <input value={value} required onChange={(e) => setValue(e.target.value)} />
        </label>
      ) : null}
      {kind === "documents" ? (
        <label className="check-row">
          <input type="checkbox" checked={reworded} onChange={(e) => setReworded(e.target.checked)} />
          Also catch reworded copies in prompts
        </label>
      ) : null}
      <Choice label="Then" value={action} options={ACTIONS} onChange={(v) => setAction(v as DlpRule["action"])} />
      <Choice label="In" value={appliesTo} options={DIRECTIONS} onChange={(v) => setAppliesTo(v as DlpRule["applies_to"])} />
      <button type="submit" disabled={save.isPending}>
        Add rule
      </button>
      {save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "Could not add the rule"}</p> : null}
    </form>
  );
}

/** The organization's own rules, beside the checks its policy already makes. */
export function CustomRules() {
  const { token } = useAuth();
  const client = useQueryClient();
  const confirm = useConfirm();
  const query = useApi<DlpRule[]>(DLP_RULES_PATH);

  const refresh = () => void client.invalidateQueries({ queryKey: ["api", DLP_RULES_PATH] });
  const failed = (error: Error) => toast.error(error.message);
  const toggle = useMutation({ mutationFn: (rule: DlpRule) => apiClient.patch(`${DLP_RULES_PATH}/${rule.id}`, { enabled: !rule.enabled }, token!), onSuccess: refresh, onError: failed });
  const rewording = useMutation({
    mutationFn: (rule: DlpRule) => apiClient.patch(`${DLP_RULES_PATH}/${rule.id}`, { config: { match_reworded: !rule.config.match_reworded } }, token!),
    onSuccess: refresh,
    onError: failed,
  });
  const browser = useMutation({ mutationFn: (rule: DlpRule) => apiClient.patch(`${DLP_RULES_PATH}/${rule.id}`, { in_browser: !rule.in_browser }, token!), onSuccess: refresh, onError: failed });
  const remove = useMutation({ mutationFn: (id: string) => apiClient.del(`${DLP_RULES_PATH}/${id}`, token!), onSuccess: refresh, onError: failed });
  const upload = useMutation({
    mutationFn: async ({ id, file, to }: { id: string; file: File; to: "list" | "documents" }) => {
      const form = new FormData();
      form.append("file", file);
      const response = await apiFetch(`${DLP_RULES_PATH}/${id}/${to}`, { method: "POST", body: form, headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) {
        const answer = (await response.json().catch(() => null)) as { detail?: { detail?: string } } | null;
        throw new Error(answer?.detail?.detail ?? "Could not read that file");
      }
    },
    onSuccess: refresh,
    onError: failed,
  });

  async function ask(rule: DlpRule) {
    const ok = await confirm({ title: "Delete this rule?", description: `${rule.name} will stop being checked. Its incidents are kept.`, confirmLabel: "Delete rule", destructive: true });
    if (ok) remove.mutate(rule.id);
  }

  const columns: Column<DlpRule>[] = [
    { key: "name", header: "Rule", cell: (r) => r.name },
    { key: "covers", header: "Looks for", cell: covers },
    { key: "direction", header: "In", cell: (r) => DIRECTIONS[r.applies_to] },
    { key: "action", header: "Action", cell: (r) => (r.enabled ? ACTIONS[r.action] : "Off") },
    { key: "browser", header: "In the browser", cell: (r) => (r.in_browser ? "Checked" : "No") },
    {
      key: "change",
      header: "Change",
      cell: (r) => (
        <div className="row-actions">
          {r.kind === "words" ? (
            <label className="btn-link">
              Upload list
              <input
                type="file"
                accept=".csv,text/csv"
                hidden
                aria-label={`Upload a list for ${r.name}`}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) upload.mutate({ id: r.id, file, to: "list" });
                  e.target.value = "";
                }}
              />
            </label>
          ) : null}
          {r.kind === "documents" ? (
            <button type="button" className="btn-link" aria-label={`${r.config.match_reworded ? "Stop" : "Start"} matching reworded copies for ${r.name}`} onClick={() => rewording.mutate(r)}>
              {r.config.match_reworded ? "Exact copies only" : "Match reworded too"}
            </button>
          ) : null}
          {r.kind === "documents" ? (
            <label className="btn-link">
              Add document
              <input
                type="file"
                accept=".txt,.md,.csv,.pdf,.docx,text/*"
                hidden
                aria-label={`Add a document to ${r.name}`}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) upload.mutate({ id: r.id, file, to: "documents" });
                  e.target.value = "";
                }}
              />
            </label>
          ) : null}
          {r.applies_to !== "answers" && r.kind !== "documents" ? (
            <button type="button" className="btn-link" aria-label={r.in_browser ? `Stop checking ${r.name} in the browser` : `Check ${r.name} in the browser`} onClick={() => browser.mutate(r)}>
              {r.in_browser ? "Stop in browser" : "Check in browser"}
            </button>
          ) : null}
          <button type="button" className="btn-link" aria-label={`Turn ${r.enabled ? "off" : "on"} ${r.name}`} onClick={() => toggle.mutate(r)}>
            {r.enabled ? "Turn off" : "Turn on"}
          </button>
          <button type="button" className="btn-link" aria-label={`Delete ${r.name}`} onClick={() => void ask(r)}>
            Delete
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <Panel title="New rule">
        <NewRule onSaved={refresh} />
      </Panel>
      <Panel title="Your rules" flush>
        <p className="trace-note">A rule checked in the browser is copied, with its words or pattern, to every computer that has the extension.</p>
        <SearchTable
          caption="Your rules"
          noun="rules"
          rows={query.data}
          isLoading={query.isLoading}
          error={query.error ? { title: "Unable to load your rules", detail: query.error.message } : null}
          columns={columns}
          getRowId={(r) => r.id}
          searchText={(r) => r.name}
          empty={{ title: "No rules of your own yet", detail: "Add one above." }}
        />
      </Panel>
    </>
  );
}
