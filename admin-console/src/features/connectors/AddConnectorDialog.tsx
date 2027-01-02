import { useState } from "react";

import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { AuthFields } from "./AuthFields";
import type { ConnectorAuth, ConnectorTemplate, CreateConnectorRequest } from "./types";

const NAME_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/;
type Source = "openapi" | "soap" | "database" | "template";

interface Props {
  open: boolean;
  templates: ConnectorTemplate[];
  onClose: () => void;
  onSave: (data: CreateConnectorRequest) => void;
  isSaving: boolean;
}

export const tableList = (text: string): string[] => text.split(/[\s,]+/).filter(Boolean);

export function AddConnectorDialog({ open, templates, onClose, onSave, isSaving }: Props) {
  const [source, setSource] = useState<Source>("openapi");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [file, setFile] = useState("");
  const [templateKey, setTemplateKey] = useState("");
  const [healthPath, setHealthPath] = useState("");
  const [auth, setAuth] = useState<ConnectorAuth>({ type: "none" });
  const [host, setHost] = useState("");
  const [port, setPort] = useState("5432");
  const [databaseName, setDatabaseName] = useState("");
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [tables, setTables] = useState("");
  const nameError = name !== "" && !NAME_PATTERN.test(name);
  const template = templates.find((t) => t.key === templateKey);
  const missingFile = (source === "openapi" || source === "soap") && !file;

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (nameError || missingFile) return;
    if (source === "database") {
      onSave({
        name,
        kind: "database",
        database: { host, port: Number(port), database: databaseName, user, password, sslmode: "verify", tables: tableList(tables) },
      });
      return;
    }
    onSave({
      name,
      kind: source === "soap" ? "soap" : "openapi",
      ...(source === "template" ? { template: templateKey } : { document: file }),
      ...(address ? { base_url: address } : {}),
      ...(healthPath ? { health_path: healthPath } : {}),
      auth,
    });
  }

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? undefined : onClose())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add connector</DialogTitle>
        </DialogHeader>
        <form onSubmit={submit} className="stack-form">
          <label className="inline-control">
            Source
            <select value={source} onChange={(e) => { setSource(e.target.value as Source); setFile(""); }}>
              <option value="openapi">OpenAPI file</option>
              <option value="soap">SOAP (WSDL file)</option>
              <option value="database">PostgreSQL database, read only</option>
              <option value="template">Template</option>
            </select>
          </label>
          <label className="inline-control">
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="orders" required maxLength={40} aria-invalid={nameError} />
          </label>
          <p className={nameError ? "mcp-field-error" : "text-muted-sm"}>Lowercase letters, digits and single hyphens. Tools appear as name__tool.</p>

          {source === "database" ? (
            <>
              <label className="inline-control">Host<input value={host} onChange={(e) => setHost(e.target.value)} required /></label>
              <label className="inline-control">Port<input type="number" min={1} max={65535} value={port} onChange={(e) => setPort(e.target.value)} required /></label>
              <label className="inline-control">Database<input value={databaseName} onChange={(e) => setDatabaseName(e.target.value)} required /></label>
              <label className="inline-control">User<input value={user} onChange={(e) => setUser(e.target.value)} autoComplete="off" required /></label>
              <label className="inline-control">
                Password
                <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required />
              </label>
              <label className="inline-control">
                Allowed tables
                <textarea value={tables} onChange={(e) => setTables(e.target.value)} placeholder={"public.orders\npublic.customers"} rows={3} required />
              </label>
              <p className="text-muted-sm">Agents can read these tables and nothing else. Use a role that only has SELECT.</p>
            </>
          ) : (
            <>
              {source === "template" ? (
                <>
                  <label className="inline-control">
                    Template
                    <select value={templateKey} onChange={(e) => setTemplateKey(e.target.value)} required>
                      <option value="">Choose…</option>
                      {templates.map((t) => (
                        <option key={t.key} value={t.key}>{t.name} (template)</option>
                      ))}
                    </select>
                  </label>
                  <p className="text-muted-sm">A template is a starting point. It has not been tried against a real system.</p>
                </>
              ) : (
                <label className="inline-control">
                  {source === "soap" ? "WSDL file" : "OpenAPI file (JSON or YAML)"}
                  <input
                    type="file"
                    accept={source === "soap" ? ".wsdl,.xml" : ".json,.yaml,.yml"}
                    onChange={(e) => void e.target.files?.[0]?.text().then(setFile)}
                  />
                </label>
              )}
              <label className="inline-control">
                Address of the system
                <input type="url" value={address} onChange={(e) => setAddress(e.target.value)} placeholder={template?.address_hint ?? "Taken from the file when it has one"} required={source === "template"} />
              </label>
              <AuthFields auth={auth} onChange={setAuth} />
              {source !== "soap" ? (
                <label className="inline-control">
                  Health check path (optional)
                  <input value={healthPath} onChange={(e) => setHealthPath(e.target.value)} placeholder="/me" />
                </label>
              ) : null}
            </>
          )}
          <p className="text-muted-sm">Operations that change data start switched off.</p>
          <DialogFooter>
            <button type="button" onClick={onClose} className="btn-outline">Cancel</button>
            <button type="submit" disabled={isSaving || nameError || missingFile} className="bg-accent-sky">
              {isSaving ? "Adding…" : "Add connector"}
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
