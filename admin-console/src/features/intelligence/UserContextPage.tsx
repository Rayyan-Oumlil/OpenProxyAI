import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const PATH = "/api/v1/me/context";

type Context = { enabled: boolean; style: string; tasks: string; language: string };

const FIELDS = [
  ["style", "Writing style", 500],
  ["tasks", "Usual tasks", 500],
  ["language", "Language", 60],
] as const;

function Editor({ start }: { start: Context }) {
  const send = useSend();
  const [fields, setFields] = useState(start);
  const save = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "put", path: PATH, body: fields });
  };
  return (
    <form className="stack-form" onSubmit={save}>
      {FIELDS.map(([key, label, max]) => (
        <label key={key} className="inline-control">
          {label}
          <input maxLength={max} value={fields[key]} onChange={(e) => setFields({ ...fields, [key]: e.target.value })} />
        </label>
      ))}
      <label className="check-row">
        <input type="checkbox" checked={fields.enabled} onChange={(e) => setFields({ ...fields, enabled: e.target.checked })} />
        Add this to my assistant chats
      </label>
      <div className="row-actions">
        <button type="submit" disabled={send.isPending}>
          Save
        </button>
        <button type="button" disabled={send.isPending} onClick={() => send.mutate({ method: "delete", path: PATH }, { onSuccess: () => setFields({ enabled: false, style: "", tasks: "", language: "" }) })}>
          Delete it
        </button>
      </div>
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
    </form>
  );
}

export function UserContextPage() {
  const context = useApi<Context>(PATH);
  return (
    <section className="page-wrap">
      <PageHeader title="User context" description="What you want an assistant to know about you. Only what you write here, only if you turn it on." />
      <Panel title="Your own">
        <Loaded query={context}>{(data) => <Editor start={data} />}</Loaded>
      </Panel>
    </section>
  );
}
