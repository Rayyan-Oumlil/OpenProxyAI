import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import type { ApiKeyResponse } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { SearchTable } from "../../components/screen/SearchTable";
import { StatStrip } from "../../components/screen/StatStrip";
import { useApi } from "../../components/screen/useApi";
import type { Column } from "../../components/ui/DataTable";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";
import { Identities } from "./Identities";
import type { Agent, AgentsSummary, Approval } from "./types";

export const AGENTS_PATH = "/api/v1/agents";
const APPROVALS_PATH = "/api/v1/approvals";

const STATE = { healthy: ["ok", "Healthy"], new: ["neutral", "New"], paused: ["warn", "Paused"] } as const;

function useSend() {
  const { token } = useAuth();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => apiClient.post(path, body, token!),
    onSuccess: () => client.invalidateQueries({ queryKey: ["api"] }),
  });
}

const failure = (error: unknown) => (error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null);

function Register() {
  const keys = useApi<ApiKeyResponse[]>("/api/v1/api-keys");
  const send = useSend();
  const [name, setName] = useState("");
  const [purpose, setPurpose] = useState("");
  const [key, setKey] = useState("");
  const [tools, setTools] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const sign_off = tools.split(",").map((t) => t.trim()).filter(Boolean);
    send.mutate({ path: AGENTS_PATH, body: { name, purpose, api_key_id: key, limits: { sign_off } } });
  };

  return (
    <form className="composer__row" onSubmit={submit}>
      <label className="inline-control">
        Agent name
        <input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="inline-control">
        Purpose
        <input maxLength={500} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
      </label>
      <label className="inline-control">
        Its key
        <select required value={key} onChange={(e) => setKey(e.target.value)}>
          <option value="">Choose a key</option>
          {(keys.data ?? []).filter((k) => k.is_active).map((k) => (
            <option key={k.id} value={k.id}>
              {k.name ?? k.key_prefix}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Tools that need approval
        <input value={tools} placeholder="server__tool, comma separated" onChange={(e) => setTools(e.target.value)} />
      </label>
      <button type="submit" disabled={send.isPending}>
        Register agent
      </button>
      {failure(send.error)}
    </form>
  );
}

function Waiting() {
  const approvals = useApi<Approval[]>(APPROVALS_PATH);
  const send = useSend();
  const decide = (id: string, approve: boolean) => send.mutate({ path: `${APPROVALS_PATH}/${id}/decide`, body: { approve } });

  return (
    <Panel title="Waiting for approval">
      <Loaded query={approvals}>
        {(rows) =>
          rows.length === 0 ? (
            <p className="trace-note">No tool call is waiting.</p>
          ) : (
            <ul>
              {rows.map((a) => (
                <li key={a.id} className="composer__row">
                  <span>
                    {a.agent}: <code>{a.tool}</code>
                  </span>
                  <code>{a.preview}</code>
                  <button type="button" aria-label={`Approve ${a.tool}`} disabled={send.isPending} onClick={() => decide(a.id, true)}>
                    Approve
                  </button>
                  <button type="button" aria-label={`Deny ${a.tool}`} disabled={send.isPending} onClick={() => decide(a.id, false)}>
                    Deny
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
      {failure(send.error)}
    </Panel>
  );
}

export function AgentsPage() {
  const summary = useApi<AgentsSummary>(AGENTS_PATH);
  const send = useSend();

  const columns: Column<Agent>[] = [
    {
      key: "name",
      header: "Agent",
      cell: (a) => (
        <>
          <strong>{a.name}</strong>
          <div className="trace-note">{[a.purpose, a.owner].filter(Boolean).join(" · ")}</div>
        </>
      ),
    },
    { key: "today", header: "Today", align: "right", mono: true, cell: (a) => formatNumber(a.actions_today) },
    { key: "state", header: "State", cell: (a) => <Chip tone={STATE[a.state][0]}>{STATE[a.state][1]}</Chip> },
    {
      key: "switch",
      header: "",
      cell: (a) => {
        const verb = a.state === "paused" ? "Resume" : "Pause";
        return (
          <button
            type="button"
            aria-label={`${verb} ${a.name}`}
            disabled={send.isPending}
            onClick={() => send.mutate({ path: `${AGENTS_PATH}/${a.id}/${verb.toLowerCase()}` })}
          >
            {verb}
          </button>
        );
      },
    },
  ];

  return (
    <section className="page-wrap">
      <PageHeader title="Agents" description="What each agent is for, what it did, and what waits for a person." />
      <Loaded query={summary}>
        {(data) => (
          <>
            <StatStrip
              stats={[
                { label: "Agents", value: formatNumber(data.agents.length) },
                { label: "Actions today", value: formatNumber(data.actions_today), note: "Tool calls through the gateway" },
                { label: "Waiting for approval", value: formatNumber(data.waiting_approval) },
                { label: "Loops stopped today", value: formatNumber(data.loops_stopped) },
              ]}
            />
            <Panel flush>
              <SearchTable
                caption="Agents"
                noun="agents"
                rows={data.agents}
                columns={columns}
                getRowId={(a) => a.id}
                searchText={(a) => `${a.name} ${a.owner} ${a.purpose}`}
                empty={{ title: "No agent yet", detail: "Register one on one of your API keys." }}
              />
            </Panel>
            {failure(send.error)}
          </>
        )}
      </Loaded>
      <Waiting />
      <Identities agents={summary.data?.agents ?? []} />
      <Panel title="Register an agent">
        <Register />
      </Panel>
    </section>
  );
}
