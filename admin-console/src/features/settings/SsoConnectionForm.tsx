import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { Panel } from "../../components/screen/Panel";
import { useAuth } from "../../state/AuthContext";

type Protocol = "oidc" | "saml";

interface FieldSpec {
  name: string;
  label: string;
  secret?: boolean;
  multiline?: boolean;
}

const FIELDS: Record<Protocol, FieldSpec[]> = {
  oidc: [
    { name: "issuer_url", label: "Issuer URL" },
    { name: "client_id", label: "Client ID" },
    { name: "client_secret", label: "Client secret", secret: true },
  ],
  saml: [
    { name: "idp_entity_id", label: "Identity provider entity ID" },
    { name: "idp_sso_url", label: "Sign-in URL" },
    { name: "idp_x509_cert", label: "Signing certificate (PEM)", multiline: true },
  ],
};

export function SsoConnectionForm({ path, onCreated }: { path: string; onCreated: () => void }) {
  const { token } = useAuth();
  const [protocol, setProtocol] = useState<Protocol>("oidc");
  const [values, setValues] = useState<Record<string, string>>({});

  const create = useMutation({
    mutationFn: (body: Record<string, string | null>) => apiClient.post(path, body, token!),
    onSuccess: () => {
      setValues({});
      onCreated();
    },
  });

  const fields = FIELDS[protocol];
  const complete = Boolean(values.provider_name?.trim()) && fields.every((f) => values[f.name]?.trim());
  const set = (name: string, value: string) => setValues((current) => ({ ...current, [name]: value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate({
      protocol,
      provider_name: values.provider_name.trim(),
      domain_hint: values.domain_hint?.trim() || null,
      ...Object.fromEntries(fields.map((f) => [f.name, values[f.name].trim()])),
    });
  }

  const input = ({ name, label, secret, multiline }: FieldSpec) => (
    <label key={name} className="inline-control">
      {label}
      {multiline ? (
        <textarea rows={4} value={values[name] ?? ""} onChange={(e) => set(name, e.target.value)} />
      ) : (
        <input type={secret ? "password" : "text"} autoComplete="off" value={values[name] ?? ""} onChange={(e) => set(name, e.target.value)} />
      )}
    </label>
  );

  return (
    <Panel title="Add a connection">
      <form className="stack" onSubmit={submit}>
        <div className="field-grid">
          <label className="inline-control">
            Protocol
            <select value={protocol} onChange={(e) => setProtocol(e.target.value as Protocol)}>
              <option value="oidc">OpenID Connect</option>
              <option value="saml">SAML</option>
            </select>
          </label>
          {input({ name: "provider_name", label: "Name" })}
          {input({ name: "domain_hint", label: "Email domain (optional)" })}
          {fields.map(input)}
        </div>
        {create.isError ? <p role="alert">{create.error instanceof Error ? create.error.message : "Could not add the connection"}</p> : null}
        <div className="row-actions">
          <button type="submit" disabled={!complete || create.isPending}>
            Add connection
          </button>
        </div>
      </form>
    </Panel>
  );
}
