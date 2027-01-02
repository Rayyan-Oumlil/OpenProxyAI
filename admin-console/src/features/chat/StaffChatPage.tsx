import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";
import { Problem } from "../factory/Problem";
import { useSend } from "../review/send";

const PATH = "/api/v1/assistants";

type Mine = { id: string; name: string; memory: boolean };
type Message = { role: "user" | "assistant"; content: string };
type Reply = { answer: string; sources: string[]; tools_used: string[]; pending: { tool: string } | null };
type Action = { id: string; tool: string; status: string; answer: string | null };

function Chat({ assistant }: { assistant: Mine }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [last, setLast] = useState<Reply | null>(null);
  const ask = useMutation({
    mutationFn: (sent: Message[]) => apiClient.post<Reply>(`${PATH}/${assistant.id}/chat`, { messages: sent.slice(-39) }, token!),
    onSuccess: (reply, sent) => {
      setMessages([...sent, { role: "assistant", content: reply.answer || "(no answer)" }]);
      setLast(reply);
      setDraft("");
      client.invalidateQueries({ queryKey: ["api"] });
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    ask.mutate([...messages, { role: "user", content: draft.trim() }]);
  };
  return (
    <Panel title={assistant.name}>
      <ol className="stack-form" aria-live="polite">
        {messages.map((m, i) => (
          <li key={i}>
            <span className="trace-note">{m.role === "user" ? "You" : assistant.name}</span>
            <p>{m.content}</p>
          </li>
        ))}
      </ol>
      {last?.sources.length ? <p className="trace-note">Sources: {last.sources.join(", ")}</p> : null}
      {last?.pending ? <p className="trace-note">Waiting for an administrator: {last.pending.tool}</p> : null}
      <Problem error={ask.error} />
      <form className="composer__row" onSubmit={submit}>
        <label className="inline-control">
          Message
          <input required maxLength={4000} value={draft} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <button type="submit" disabled={ask.isPending}>
          Send
        </button>
      </form>
    </Panel>
  );
}

function Memory({ assistant }: { assistant: Mine }) {
  const path = `${PATH}/${assistant.id}/memories`;
  const kept = useApi<{ id: string; text: string }[]>(path);
  const send = useSend();
  return (
    <Panel title="What it remembers about you">
      <Problem error={send.error} />
      {kept.data?.length ? (
        <ul className="stack-form">
          {kept.data.map((m) => (
            <li key={m.id} className="row-actions">
              <span>{m.text}</span>
              <button type="button" aria-label={`Forget: ${m.text}`} disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: `${path}/${m.id}` })}>
                Forget
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="trace-note">Nothing. Ask it to remember something and it appears here.</p>
      )}
    </Panel>
  );
}

function Requests() {
  const actions = useApi<Action[]>("/api/v1/assistant-actions");
  if (!actions.data?.length) return null;
  const STATUS: Record<string, string> = { pending: "Waiting", running: "Running", done: "Done", rejected: "Declined", failed: "Failed" };
  return (
    <Panel title="Your requests that needed approval">
      <ul className="stack-form">
        {actions.data.slice(0, 10).map((a) => (
          <li key={a.id}>
            <strong>{a.tool}</strong> <span className="trace-note">{STATUS[a.status]}</span>
            {a.answer ? <p>{a.answer}</p> : null}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export function StaffChatPage() {
  const mine = useApi<Mine[]>(`${PATH}/mine`);
  const [open, setOpen] = useState("");
  return (
    <section className="page-wrap">
      <PageHeader title="Assistant chat" description="Ask the assistants your organization published for you." />
      <Loaded query={mine}>
        {(rows) => {
          const chosen = rows.find((a) => a.id === open) ?? rows[0];
          if (!chosen) return <p className="trace-note">No assistant is published for you yet.</p>;
          return (
            <>
              {rows.length > 1 ? (
                <label className="inline-control">
                  Assistant
                  <select value={chosen.id} onChange={(e) => setOpen(e.target.value)}>
                    {rows.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <Chat key={chosen.id} assistant={chosen} />
              {chosen.memory ? <Memory assistant={chosen} /> : null}
              <Requests />
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
