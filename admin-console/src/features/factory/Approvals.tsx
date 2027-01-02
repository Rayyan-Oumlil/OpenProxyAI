import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { useSend } from "../review/send";
import { Problem } from "./Problem";

const ACTIONS = "/api/v1/assistant-actions";

type Action = { id: string; assistant: string; asked_by: string; tool: string; arguments: Record<string, unknown>; status: string };

/** Tool calls that wait for an administrator. Nothing shows when there are none. */
export function Approvals() {
  const actions = useApi<Action[]>(ACTIONS);
  const send = useSend();
  const waiting = actions.data?.filter((a) => a.status === "pending") ?? [];
  if (!waiting.length) return null;
  const decide = (id: string, verb: "approve" | "reject") => send.mutate({ method: "post", path: `${ACTIONS}/${id}/${verb}`, body: {} });
  return (
    <Panel title="Waiting for your approval">
      <Problem error={send.error} />
      <ul className="stack-form">
        {waiting.map((a) => (
          <li key={a.id}>
            <p>
              <strong>{a.tool}</strong> <span className="trace-note">asked through {a.assistant} by {a.asked_by}</span>
            </p>
            <pre>{JSON.stringify(a.arguments, null, 2)}</pre>
            <div className="row-actions">
              <button type="button" aria-label={`Approve ${a.tool} for ${a.asked_by}`} disabled={send.isPending} onClick={() => decide(a.id, "approve")}>
                Approve
              </button>
              <button type="button" aria-label={`Decline ${a.tool} for ${a.asked_by}`} disabled={send.isPending} onClick={() => decide(a.id, "reject")}>
                Decline
              </button>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
