import { useState } from "react";
import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { ScoringPanel } from "./ScoringPanel";
import { useSend } from "./send";

export const QUEUE_PATH = "/api/v1/review-queue";

export type Waiting = { request_id: string; reason: string; score: number; question: string; answer: string };

export function ReviewQueuePage() {
  const queue = useApi<Waiting[]>(`${QUEUE_PATH}?limit=100`);
  const send = useSend();
  const [ticked, setTicked] = useState<ReadonlySet<string>>(new Set());

  const toggle = (id: string) => setTicked((now) => new Set(now.has(id) ? [...now].filter((other) => other !== id) : [...now, id]));
  // Only what is still on screen: a row decided elsewhere is not sent.
  const chosen = (queue.data ?? []).map((item) => item.request_id).filter((id) => ticked.has(id));
  const decide = (approve: boolean) =>
    send.mutate({ method: "post", path: `${QUEUE_PATH}/decide`, body: { request_ids: chosen, approve } }, { onSuccess: () => setTicked(new Set()) });

  return (
    <section className="page-wrap">
      <PageHeader
        title="Review queue"
        description="Good and marked-down conversations, waiting for a person. Only what you approve is kept."
        actions={
          <>
            <Link className="btn-link" to="/knowledge">
              Approved knowledge
            </Link>
            <button type="button" className="btn-outline" disabled={!chosen.length || send.isPending} onClick={() => decide(false)}>
              Reject selected
            </button>
            <button type="button" disabled={!chosen.length || send.isPending} onClick={() => decide(true)}>
              Approve selected
            </button>
          </>
        }
      />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="Waiting">
        <Loaded query={queue}>
          {(items) =>
            items.length === 0 ? (
              <p className="trace-note">Nothing is waiting.</p>
            ) : (
              <ul className="stack-form">
                {items.map((item) => (
                  <li key={item.request_id}>
                    <label className="flex items-center gap-2">
                      <input type="checkbox" aria-label={`Select: ${item.question}`} checked={ticked.has(item.request_id)} onChange={() => toggle(item.request_id)} />
                      <strong>{item.question}</strong>
                      <span className="trace-note">{item.reason}</span>
                    </label>
                    <p>{item.answer}</p>
                  </li>
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
      <ScoringPanel />
    </section>
  );
}
