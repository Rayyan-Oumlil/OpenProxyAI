import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiFetch } from "../../api/transport";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { useSend } from "../review/send";

const PATH = "/api/v1/dlp/discovery/files";

type Scanned = { id: string; name: string; source: string; sensitive_types: string[]; risk: "low" | "medium" | "high"; scanned_at: string };

const RISK = { low: "Low", medium: "Medium", high: "High" };

export function DiscoveryPage() {
  const { token } = useAuth();
  const client = useQueryClient();
  const files = useApi<Scanned[]>(PATH);
  const send = useSend();
  const upload = useMutation({
    mutationFn: async (file: File) => {
      const body = new FormData();
      body.append("file", file);
      const response = await apiFetch(PATH, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body });
      if (!response.ok) {
        const answer = (await response.json().catch(() => null)) as { detail?: { detail?: string } } | null;
        throw new Error(answer?.detail?.detail ?? `Scan failed (${response.status})`);
      }
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["api"] }),
  });
  const error = upload.error ?? send.error;

  return (
    <section className="page-wrap">
      <PageHeader title="Data discovery" description="See what is sensitive in a file before it goes anywhere an assistant can read it. The text is not kept." />
      {error ? <p role="alert">{error instanceof Error ? error.message : "That did not work"}</p> : null}
      <Panel title="Scan a text, PDF or Word file">
        <label className="inline-control">
          Scan a file
          <input
            type="file"
            accept=".txt,.md,.csv,.pdf,.docx,text/*"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload.mutate(file);
              e.target.value = "";
            }}
          />
        </label>
      </Panel>
      <Panel title="Scanned files">
        <Loaded query={files}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">Nothing scanned yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((f) => (
                  <li key={f.id} className="row-actions">
                    <strong>{f.name}</strong>
                    <span>{RISK[f.risk]} risk</span>
                    <span className="trace-note">{f.sensitive_types.map((t) => t.replaceAll("_", " ")).join(", ") || "Nothing sensitive found"}</span>
                    <button type="button" aria-label={`Remove ${f.name}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${PATH}/${f.id}` })}>
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
    </section>
  );
}
