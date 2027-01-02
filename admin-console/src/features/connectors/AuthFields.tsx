import type { AuthType, ConnectorAuth } from "./types";

interface Props {
  auth: ConnectorAuth;
  onChange: (auth: ConnectorAuth) => void;
}

function Field({ label, value, secret, onChange }: { label: string; value: string; secret?: boolean; onChange: (v: string) => void }) {
  return (
    <label className="inline-control">
      {label}
      <input type={secret ? "password" : "text"} value={value} autoComplete={secret ? "new-password" : "off"} required onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function AuthFields({ auth, onChange }: Props) {
  const set = (key: keyof ConnectorAuth) => (value: string) => onChange({ ...auth, [key]: value });
  return (
    <>
      <label className="inline-control">
        Authentication
        <select value={auth.type} onChange={(e) => onChange({ type: e.target.value as AuthType })}>
          <option value="none">None</option>
          <option value="bearer">Bearer token</option>
          <option value="basic">User name and password</option>
          <option value="api_key">API key header</option>
        </select>
      </label>
      {auth.type === "bearer" ? <Field label="Token" secret value={auth.token ?? ""} onChange={set("token")} /> : null}
      {auth.type === "basic" ? (
        <>
          <Field label="User name" value={auth.username ?? ""} onChange={set("username")} />
          <Field label="Password" secret value={auth.password ?? ""} onChange={set("password")} />
        </>
      ) : null}
      {auth.type === "api_key" ? (
        <>
          <Field label="Header name" value={auth.header ?? ""} onChange={set("header")} />
          <Field label="Key" secret value={auth.value ?? ""} onChange={set("value")} />
        </>
      ) : null}
    </>
  );
}
