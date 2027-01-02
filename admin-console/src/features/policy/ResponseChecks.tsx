import type { PolicyConfigRequest } from "../../api/types";

const CHECKS = [
  ["links", "Remove links that send data out", "Images from other sites, and links carrying a long string."],
  ["hidden_text", "Remove hidden characters", "Text a person cannot see but a model reads."],
  ["active_html", "Remove running markup", "Scripts, frames and event handlers outside code blocks."],
] as const;

type Props = { form: PolicyConfigRequest; setForm: (update: (form: PolicyConfigRequest) => PolicyConfigRequest) => void; isAdmin: boolean };

export function ResponseChecks({ form, setForm, isAdmin }: Props) {
  const chosen = form.response_checks ?? [];
  return (
    <div className="stack-form" style={{ marginLeft: "1.75rem" }}>
      {CHECKS.map(([key, label, note]) => (
        <label key={key} className="check-row">
          <input
            type="checkbox"
            aria-label={label}
            disabled={!isAdmin}
            checked={chosen.includes(key)}
            onChange={() => setForm((f) => ({ ...f, response_checks: chosen.includes(key) ? chosen.filter((c) => c !== key) : [...chosen, key] }))}
          />
          <div>
            <span style={{ fontSize: "0.9rem" }}>{label}</span>
            <p style={{ color: "var(--muted)", fontSize: "0.82rem", margin: "1px 0 0" }}>{note}</p>
          </div>
        </label>
      ))}
      {chosen.includes("links") && (
        <label className="inline-control">
          Sites whose links are left alone, separated by commas
          <input
            disabled={!isAdmin}
            defaultValue={(form.response_link_hosts ?? []).join(", ")}
            onChange={(e) => setForm((f) => ({ ...f, response_link_hosts: e.target.value.split(",").map((h) => h.trim()).filter(Boolean) }))}
          />
        </label>
      )}
    </div>
  );
}
