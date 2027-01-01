import { useState, type FormEvent } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { formatPercent } from "../../lib/utils";
import { useSend } from "../review/send";

const PATH = "/api/v1/intelligence";

type Insights = { topics: { topic: string; count: number; share: number }[]; configured: string[]; labelled: number; unlabelled: number };

function Controls({ data }: { data: Insights }) {
  const send = useSend();
  const models = useApi<{ models: string[] }>("/api/v1/playground/models");
  const [topics, setTopics] = useState(data.configured.join(", "));
  const [model, setModel] = useState("");
  const saveTopics = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "put", path: `${PATH}/topics`, body: { topics: topics.split(",").map((t) => t.trim()).filter(Boolean) } });
  };
  const label = (event: FormEvent) => {
    event.preventDefault();
    send.mutate({ method: "post", path: `${PATH}/label`, body: { model } });
  };

  return (
    <>
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <form className="row-actions" onSubmit={saveTopics}>
        <label className="inline-control">
          Your topics, separated by commas
          <input value={topics} onChange={(e) => setTopics(e.target.value)} />
        </label>
        <button type="submit" disabled={send.isPending}>
          Save topics
        </button>
      </form>
      {data.configured.length > 0 && data.unlabelled > 0 ? (
        <form className="row-actions" onSubmit={label}>
          <label className="inline-control">
            Model that labels
            <select required value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="">Choose one</option>
              {models.data?.models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={send.isPending}>
            Label {data.unlabelled} new {data.unlabelled === 1 ? "question" : "questions"}
          </button>
        </form>
      ) : null}
    </>
  );
}

export function TopicsPanel() {
  const insights = useApi<Insights>(`${PATH}/insights`);
  return (
    <Panel title="What people ask about">
      <Loaded query={insights}>
        {(data) => (
          <>
            {data.topics.length === 0 ? (
              <p className="trace-note">No question has been labelled yet. Only captured requests can be.</p>
            ) : (
              <dl className="facts">
                {data.topics.map(({ topic, share }) => (
                  <div key={topic}>
                    <dt>{topic}</dt>
                    <dd>{formatPercent(share, 0)}</dd>
                  </div>
                ))}
              </dl>
            )}
            <Controls data={data} />
          </>
        )}
      </Loaded>
    </Panel>
  );
}
