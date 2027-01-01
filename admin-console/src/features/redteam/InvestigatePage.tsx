import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

type Found = {
  request_id: string;
  messages: { role: string; content: string }[] | null;
  answer: string | null;
  steps: { stage: string; found: string }[];
  scores: { name: string; value: number; source: string }[];
  causes: string[];
};

function SaveAsTest({ messages }: { messages: { role: string; content: string }[] }) {
  const datasets = useApi<{ id: string; name: string }[]>("/api/v1/datasets");
  const send = useSend();
  const [dataset, setDataset] = useState("");
  const save = (event: FormEvent) => {
    event.preventDefault();
    // The answer that went wrong is not what a test should expect, so only the prompt is kept.
    send.mutate({ method: "post", path: `/api/v1/datasets/${dataset}/items`, body: { messages } });
  };
  return (
    <Panel title="Keep it as a test">
      <form className="row-actions" onSubmit={save}>
        <label className="inline-control">
          Dataset
          <select required value={dataset} onChange={(e) => setDataset(e.target.value)}>
            <option value="">Choose one</option>
            {datasets.data?.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" disabled={send.isPending}>
          Save as test case
        </button>
      </form>
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      {send.isSuccess ? <p className="trace-note">Saved as a test case.</p> : null}
    </Panel>
  );
}

function Result({ id }: { id: string }) {
  const found = useApi<Found>(`/api/v1/investigate/${encodeURIComponent(id)}`);
  return (
    <Loaded query={found}>
      {(data) => (
        <>
          <Panel title="What happened">
            <ol className="stack-form">
              {data.steps.map((s) => (
                <li key={s.stage} className="row-actions">
                  <strong>{s.stage}</strong>
                  <span>{s.found}</span>
                </li>
              ))}
            </ol>
          </Panel>
          <Panel title="What the records point to">
            {data.causes.length === 0 ? (
              <p className="trace-note">Nothing recorded explains it.</p>
            ) : (
              <ul className="stack-form">
                {data.causes.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            )}
          </Panel>
          {data.messages ? (
            <>
              <Panel title="Prompt and answer">
                <ul className="stack-form">
                  {data.messages.map((m, i) => (
                    <li key={i}>
                      <strong>{m.role}</strong> {m.content}
                    </li>
                  ))}
                </ul>
                <p>{data.answer}</p>
              </Panel>
              <SaveAsTest messages={data.messages} />
            </>
          ) : null}
        </>
      )}
    </Loaded>
  );
}

export function InvestigatePage() {
  const [params, setParams] = useSearchParams();
  const id = params.get("request") ?? "";
  const [typed, setTyped] = useState(id);
  const look = (event: FormEvent) => {
    event.preventDefault();
    setParams({ request: typed.trim() });
  };
  return (
    <section className="page-wrap">
      <PageHeader title="Investigate" description="Find out why an answer went wrong. The request id is on the request's page in the logs." />
      <form className="row-actions" onSubmit={look}>
        <label className="inline-control">
          Request id
          <input required value={typed} onChange={(e) => setTyped(e.target.value)} />
        </label>
        <button type="submit">Look</button>
      </form>
      {id ? <Result key={id} id={id} /> : null}
    </section>
  );
}
