import { useState, type FormEvent } from "react";

import { apiClient } from "../../api/client";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuth } from "../../state/AuthContext";

const STATUS: Record<string, [Tone, string]> = { met: ["ok", "Met"], partly: ["warn", "Partly"], not_met: ["err", "Not met"] };

export type Framework = {
  key: string;
  name: string;
  note: string;
  sources: string[];
  checked: string;
  controls: { id: string; title: string; status: string; evidence: string[]; your_part: string }[];
};

const day = (ago: number) => new Date(Date.now() - ago * 86_400_000).toISOString().slice(0, 10);

function Export() {
  const { token } = useAuth();
  const [start, setStart] = useState(day(90));
  const [end, setEnd] = useState(day(0));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const download = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const blob = await apiClient.getBlob(`/api/v1/governance/evidence?start=${start}&end=${end}`, token!);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `evidence-${start}-${end}.${blob.type.includes("zip") ? "zip" : "json"}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="composer__row" onSubmit={download}>
      <label className="inline-control">
        From
        <input type="date" required value={start} onChange={(e) => setStart(e.target.value)} />
      </label>
      <label className="inline-control">
        To
        <input type="date" required value={end} onChange={(e) => setEnd(e.target.value)} />
      </label>
      <button type="submit" disabled={busy}>
        Download evidence pack
      </button>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  );
}

export function FrameworksPage() {
  const frameworks = useApi<Framework[]>("/api/v1/governance/frameworks");
  const [chosen, setChosen] = useState("");

  return (
    <section className="page-wrap">
      <PageHeader title="Frameworks" description="What your records show against each framework today, and what stays yours to do." />
      <Panel title="Evidence pack">
        <p className="trace-note">Records for the period with a hash of each file. No prompt or answer is included.</p>
        <Export />
      </Panel>
      <Loaded query={frameworks}>
        {(rows) => {
          const framework = rows.find((f) => f.key === chosen) ?? rows[0];
          if (!framework) return <p className="trace-note">No framework.</p>;
          const count = (status: string) => framework.controls.filter((c) => c.status === status).length;
          return (
            <Panel title={framework.name}>
              <label className="inline-control">
                Framework
                <select value={framework.key} onChange={(e) => setChosen(e.target.value)}>
                  {rows.map((f) => (
                    <option key={f.key} value={f.key}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </label>
              <p className="trace-note">
                {count("met")} met · {count("partly")} partly · {count("not_met")} not met. {framework.note}{" "}
                <a href={framework.sources[0]} target="_blank" rel="noreferrer">
                  Source
                </a>
                , checked {framework.checked}.
              </p>
              <ul className="stack-form">
                {framework.controls.map((c) => (
                  <li key={c.id}>
                    <div className="composer__row">
                      <strong>
                        {c.id} {c.title}
                      </strong>
                      <Chip tone={STATUS[c.status][0]}>{STATUS[c.status][1]}</Chip>
                    </div>
                    <p className="trace-note">{c.evidence.join(" ")}</p>
                    <p className="trace-note">Yours to do: {c.your_part}</p>
                  </li>
                ))}
              </ul>
            </Panel>
          );
        }}
      </Loaded>
    </section>
  );
}
