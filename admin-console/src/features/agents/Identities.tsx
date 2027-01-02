import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useSend } from "../review/send";
import type { Agent } from "./types";

type Credential = { id: string; token_prefix: string; permissions: string[]; tools: string[]; models: string[]; expires_at: string; active: boolean };

const patterns = (text: string) => text.split(",").map((t) => t.trim()).filter(Boolean);

function Credentials({ agent }: { agent: Agent }) {
  const path = `/api/v1/agents/${agent.id}/credentials`;
  const list = useApi<Credential[]>(path);
  const send = useSend();
  const [minutes, setMinutes] = useState("15");
  const [tools, setTools] = useState("");
  const [models, setModels] = useState("");
  const [token, setToken] = useState("");
  const shortOnly = agent.limits?.short_lived_only === true;

  const issue = (event: FormEvent) => {
    event.preventDefault();
    setToken("");
    const body = { ttl_seconds: Number(minutes) * 60, tools: patterns(tools), models: patterns(models) };
    send.mutate({ method: "post", path, body }, { onSuccess: (made) => setToken((made as { token: string }).token) });
  };

  return (
    <>
      <label className="inline-control">
        <input type="checkbox" checked={shortOnly} disabled={send.isPending}
          onChange={(e) => send.mutate({ method: "patch", path: `/api/v1/agents/${agent.id}`, body: { limits: { ...agent.limits, short_lived_only: e.target.checked } } })} />
        Its key only issues short-lived credentials
      </label>
      <p className="trace-note">
        The agent asks <code>POST /v1/agent-credentials</code> with its own key. A credential can only narrow what that key may do.
      </p>
      <form className="composer__row" onSubmit={issue}>
        <label className="inline-control">
          Minutes
          <input type="number" min={1} max={60} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
        </label>
        <label className="inline-control">
          Only these tools
          <input value={tools} placeholder="server__tool, comma separated" onChange={(e) => setTools(e.target.value)} />
        </label>
        <label className="inline-control">
          Only these models
          <input value={models} placeholder="openai/*" onChange={(e) => setModels(e.target.value)} />
        </label>
        <button type="submit" disabled={send.isPending}>
          Issue credential
        </button>
      </form>
      {token ? (
        <p role="status">
          Copy it now, it is not shown again: <code>{token}</code>
        </p>
      ) : null}
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Loaded query={list}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="trace-note">No credential issued yet.</p>
          ) : (
            <ul className="stack-form">
              {rows.map((c) => (
                <li key={c.id} className="composer__row">
                  <code>{c.token_prefix}</code>
                  <span className="trace-note">
                    {[c.active ? `until ${new Date(`${c.expires_at}Z`).toLocaleTimeString()}` : "no longer works", ...c.tools, ...c.models].join(" · ")}
                  </span>
                  {c.active ? (
                    <button type="button" aria-label={`Revoke ${c.token_prefix}`} onClick={() => send.mutate({ method: "delete", path: `${path}/${c.id}` })}>
                      Revoke
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </>
  );
}

export function Identities({ agents }: { agents: Agent[] }) {
  const [chosen, setChosen] = useState("");
  const agent = agents.find((a) => a.id === chosen);

  return (
    <Panel title="Agent identities">
      <label className="inline-control">
        Agent identity
        <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
          <option value="">Choose an agent</option>
          {agents.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
      {agent ? <Credentials key={agent.id} agent={agent} /> : null}
    </Panel>
  );
}
