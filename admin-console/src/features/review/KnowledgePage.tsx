import { Link } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "./send";

const PATH = "/api/v1/knowledge";

type Item = { id: string; question: string; answer: string; approved_by: string; approved_at: string };

export function KnowledgePage() {
  const knowledge = useApi<Item[]>(`${PATH}?limit=500`);
  const send = useSend();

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
                    <div className="composer__row">
                      <span className="trace-note">
                        Approved by {item.approved_by} on {item.approved_at.slice(0, 10)}
                      </span>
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
