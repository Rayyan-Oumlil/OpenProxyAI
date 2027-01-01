import { useState } from "react";
import { Link } from "react-router-dom";

import { DataTable, type Column } from "../../components/ui/DataTable";
import { formatDate } from "../../lib/utils";
import { tableList } from "./AddConnectorDialog";
import { AuthFields } from "./AuthFields";
import type { Connector, ConnectorAuth, ConnectorTool, NewVersionRequest, UpdateConnectorRequest } from "./types";

interface Props {
  connector: Connector;
  busy: boolean;
  onUpdate: (data: UpdateConnectorRequest) => void;
  onNewVersion: (data: NewVersionRequest) => void;
  onActivate: (version: number) => void;
}

function Credential({ connector, busy, onUpdate }: Pick<Props, "connector" | "busy" | "onUpdate">) {
  const isDatabase = connector.kind === "database";
  const [address, setAddress] = useState(connector.base_url);
  const [auth, setAuth] = useState<ConnectorAuth>({ type: "none" });
  const [password, setPassword] = useState("");
  const [healthPath, setHealthPath] = useState(connector.health_path ?? "");
  const moved = address !== connector.base_url;

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (isDatabase) {
      onUpdate({ password });
      setPassword("");
      return;
    }
    onUpdate({
      ...(moved ? { base_url: address } : {}),
      ...(auth.type !== "none" || (moved && connector.has_secret) ? { auth } : {}),
      health_path: healthPath,
    });
    setAuth({ type: "none" });
  }

  return (
    <form onSubmit={submit} className="stack-form" aria-label={`Connection of ${connector.name}`}>
      {isDatabase ? (
        <label className="inline-control">
          New password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required />
        </label>
      ) : (
        <>
          <label className="inline-control">Address<input type="url" value={address} onChange={(e) => setAddress(e.target.value)} required /></label>
          <AuthFields auth={auth} onChange={setAuth} />
          <p className="text-muted-sm">
            {connector.has_secret ? "A credential is stored. Choose a type to replace it; moving the address needs it again." : "No credential is stored."}
          </p>
          <label className="inline-control">Health check path<input value={healthPath} onChange={(e) => setHealthPath(e.target.value)} placeholder="/me" /></label>
        </>
      )}
      <button type="submit" className="btn-outline" disabled={busy}>Save connection</button>
    </form>
  );
}

function NewDefinition({ connector, busy, onNewVersion }: Pick<Props, "connector" | "busy" | "onNewVersion">) {
  const [tables, setTables] = useState(connector.tables.join("\n"));
  if (connector.kind === "database") {
    return (
      <form className="stack-form" onSubmit={(e) => { e.preventDefault(); onNewVersion({ tables: tableList(tables) }); }}>
        <label className="inline-control">
          Allowed tables
          <textarea value={tables} onChange={(e) => setTables(e.target.value)} rows={3} required />
        </label>
        <button type="submit" className="btn-outline" disabled={busy}>Save as new version</button>
      </form>
    );
  }
  return (
    <label className="inline-control">
      Upload a newer file
      <input
        type="file"
        accept={connector.kind === "soap" ? ".wsdl,.xml" : ".json,.yaml,.yml"}
        disabled={busy}
        onChange={(e) => void e.target.files?.[0]?.text().then((document) => onNewVersion({ document }))}
      />
    </label>
  );
}

export function ConnectorPanel({ connector, busy, onUpdate, onNewVersion, onActivate }: Props) {
  function toggle(tool: ConnectorTool) {
    const on = connector.tools.filter((t) => t.enabled).map((t) => t.name);
    onUpdate({ enabled_tools: tool.enabled ? on.filter((n) => n !== tool.name) : [...on, tool.name] });
  }

  const columns: Column<ConnectorTool>[] = [
    {
      key: "name",
      header: "Tool",
      cell: (tool) => (
        <div>
          <div className="dt__mono">{`${connector.name}__${tool.name}`}</div>
          <div className="mcp-tool-desc">{tool.description}</div>
        </div>
      ),
    },
    { key: "target", header: "Runs", cell: (tool) => <span className="dt__mono">{tool.target}</span> },
    { key: "effect", header: "Effect", cell: (tool) => (tool.write ? "Changes data" : "Reads") },
    {
      key: "enabled",
      header: "On",
      cell: (tool) => (
        <input type="checkbox" checked={tool.enabled} disabled={busy} onChange={() => toggle(tool)} aria-label={`Allow ${tool.name}`} />
      ),
    },
  ];

  return (
    <div className="mcp-tools">
      <div className="mcp-tools__bar">
        <p>
          {connector.health_detail ?? "Not tested yet."}
          {connector.health_checked_at ? ` Checked ${formatDate(connector.health_checked_at)}.` : ""}
        </p>
        <Link to="/tool-rules">Tool rules</Link>
      </div>
      <DataTable
        caption={`Tools of ${connector.name}`}
        columns={columns}
        rows={connector.tools}
        getRowId={(tool) => tool.name}
        empty={{ title: "No tools", detail: "Upload a file with at least one operation." }}
        density="compact"
      />
      {connector.skipped.length > 0 ? (
        <p className="text-muted-sm">Left out: {connector.skipped.map((s) => `${s.operation} (${s.reason})`).join("; ")}</p>
      ) : null}
      <Credential connector={connector} busy={busy} onUpdate={onUpdate} />
      <NewDefinition connector={connector} busy={busy} onNewVersion={onNewVersion} />
      <ul aria-label={`Versions of ${connector.name}`}>
        {connector.versions.map((v) => (
          <li key={v.version}>
            Version {v.version}: {v.tool_count} tools, {formatDate(v.created_at)}{" "}
            {v.version === connector.current_version ? (
              <strong>(in use)</strong>
            ) : (
              <button type="button" className="btn-outline" disabled={busy} onClick={() => onActivate(v.version)}>
                Use version {v.version}
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
