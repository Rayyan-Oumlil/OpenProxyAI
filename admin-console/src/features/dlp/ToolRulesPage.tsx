import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/tool-rules";

type ToolRule = { id: string; name: string; tool_pattern: string; argument_pattern: string; action: "monitor" | "block"; enabled: boolean };

const ACTIONS = { monitor: "Record", block: "Block" };
const EMPTY = { name: "", tool_pattern: "", argument_pattern: "", action: "monitor" };

export function ToolRulesPage() {
  const rules = useApi<ToolRule[]>(PATH);
  const send = useSend();
  const [fields, setFields] = useState(EMPTY);
  const set = (change: Partial<typeof EMPTY>) => setFields((now) => ({ ...now, ...change }));
  const add = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: PATH, body: fields }, { onSuccess: () => setFields(EMPTY) });
  };

  return (
    <section className="page-wrap">
      <PageHeader title="Tool rules" description="What happens when a model asks to use a tool." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="Rules">
        <Loaded query={rules}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No rule yet: every tool call goes through.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((r) => (
                  <li key={r.id} className="row-actions">
                    <strong>{r.name}</strong>
                    <code>{r.tool_pattern}</code>
                    <span>{ACTIONS[r.action]}</span>
                    <span className="trace-note">{r.argument_pattern ? `when the arguments match ${r.argument_pattern}` : ""}</span>
                    <button type="button" aria-label={`Turn ${r.enabled ? "off" : "on"} ${r.name}`} disabled={send.isPending} onClick={() => send.mutate({ method: "patch", path: `${PATH}/${r.id}`, body: { enabled: !r.enabled } })}>
                      {r.enabled ? "On" : "Off"}
                    </button>
                    <button type="button" aria-label={`Delete ${r.name}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${PATH}/${r.id}` })}>
                      Delete
                    </button>
                  </li>
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
      <Panel title="New rule">
        <form className="stack-form" onSubmit={add}>
          <label className="inline-control">
            Name
            <input required maxLength={120} value={fields.name} onChange={(e) => set({ name: e.target.value })} />
          </label>
          <label className="inline-control">
            Tool
            <input required maxLength={200} placeholder="payments__refund*" value={fields.tool_pattern} onChange={(e) => set({ tool_pattern: e.target.value })} />
          </label>
          <label className="inline-control">
            Only when the arguments match (optional pattern)
            <input maxLength={500} value={fields.argument_pattern} onChange={(e) => set({ argument_pattern: e.target.value })} />
          </label>
          <label className="inline-control">
            Action
            <select value={fields.action} onChange={(e) => set({ action: e.target.value })}>
              <option value="monitor">Record</option>
              <option value="block">Block</option>
            </select>
          </label>
          <button type="submit" disabled={send.isPending}>
            Add rule
          </button>
        </form>
      </Panel>
    </section>
  );
}
