import { useState } from "react";
import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "./send";

const PATH = "/api/v1/knowledge";

type Item = { id: string; question: string; answer: string; approved_by: string; approved_at: string; state?: "approved" | "draft"; synthetic?: boolean };

export function KnowledgePage() {
  const knowledge = useApi<Item[]>(`${PATH}?limit=500`);
  const send = useSend();
  const models = useApi<{ models: string[] }>("/api/v1/playground/models");
  const [model, setModel] = useState("");

  return (
    <section className="page-wrap">
      <PageHeader
        title="Approved knowledge"
        description="Questions and answers a named person approved."
        actions={
          <Link className="btn-link" to="/review-queue">
            Review queue
          </Link>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel>
        <label className="inline-control">
          Model that writes synthetic wordings
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            <option value="">None</option>
            {models.data?.models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <Loaded query={knowledge}>
          {(items) =>
            items.length === 0 ? (
              <p className="trace-note">Nothing has been approved yet.</p>
            ) : (
              <ul className="stack-form">
                {items.map((item) => (
                  <li key={item.id}>
                    <strong>{item.question}</strong>
                    <p>{item.answer}</p>
                    <div className="row-actions">
                      <span className="trace-note">
                        {item.synthetic ? "Synthetic. " : ""}
                        {item.state === "draft" ? "A draft waiting to be kept." : `Approved by ${item.approved_by} on ${item.approved_at.slice(0, 10)}`}
                      </span>
                      {item.state === "draft" ? (
                        <button type="button" aria-label={`Keep: ${item.question}`} disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${item.id}/keep`, body: {} })}>
                          Keep
                        </button>
                      ) : null}
                      {model && !item.synthetic ? (
                        <button type="button" aria-label={`Reword: ${item.question}`} disabled={send.isPending} onClick={() => send.mutate({ method: "post", path: `${PATH}/${item.id}/synthetic`, body: { model } })}>
                          Reword
                        </button>
                      ) : null}
                      <button type="button" aria-label={`Remove: ${item.question}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${PATH}/${item.id}` })}>
                        Remove
                      </button>
                    </div>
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
