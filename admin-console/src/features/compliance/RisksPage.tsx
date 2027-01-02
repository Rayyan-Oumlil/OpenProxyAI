import { useState, type FormEvent } from "react";

import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

const RISKS_PATH = "/api/v1/governance/risks";
const LEVELS: Record<string, Tone> = { high: "err", medium: "warn", low: "neutral" };
const STATUSES = ["open", "mitigating", "accepted", "closed"];

export type Link = { kind: string; ref: string; label: string | null };
export type Risk = {
  id: string;
  title: string;
  level: string;
  score: number;
  status: string;
  mitigation: string;
  owner: string | null;
  review_by: string | null;
  links: Link[];
};

function Row({ risk, send }: { risk: Risk; send: ReturnType<typeof useSend> }) {
  const [reviewBy, setReviewBy] = useState(risk.review_by ?? "");
  const change = (body: object) => send.mutate({ method: "patch", path: `${RISKS_PATH}/${risk.id}`, body });

  return (
    <li className="composer__row">
      <strong>{risk.title}</strong>
      <Chip tone={LEVELS[risk.level]}>
        {risk.level} · {risk.score}
      </Chip>
      <span className="trace-note">
        {[risk.owner ?? "No owner", ...risk.links.map((l) => l.label ?? `${l.kind} no longer present`)].join(" · ")}
      </span>
      <label className="inline-control">
        Status
        <select aria-label={`Status of ${risk.title}`} value={risk.status} onChange={(e) => change({ status: e.target.value })}>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Review by
        <input type="date" aria-label={`Review date of ${risk.title}`} value={reviewBy} onChange={(e) => setReviewBy(e.target.value)}
          onBlur={() => reviewBy !== (risk.review_by ?? "") && change({ review_by: reviewBy || null })} />
      </label>
      <button type="button" aria-label={`Delete ${risk.title}`} disabled={send.isPending}
        onClick={() => send.mutate({ method: "delete", path: `${RISKS_PATH}/${risk.id}` })}>
        Delete
      </button>
    </li>
  );
}

function NewRisk({ send }: { send: ReturnType<typeof useSend> }) {
  const options = useApi<Link[]>(`${RISKS_PATH}/link-options`);
  const [title, setTitle] = useState("");
  const [mitigation, setMitigation] = useState("");
  const [likelihood, setLikelihood] = useState("3");
  const [impact, setImpact] = useState("3");
  const [about, setAbout] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const [kind, ...ref] = about.split("|");
    const links = about ? [{ kind, ref: ref.join("|") }] : [];
    send.mutate(
      { method: "post", path: RISKS_PATH, body: { title, mitigation, likelihood: Number(likelihood), impact: Number(impact), links } },
      { onSuccess: () => { setTitle(""); setMitigation(""); setAbout(""); } },
    );
  };
  const score = (label: string, value: string, change: (v: string) => void) => (
    <label className="inline-control">
      {label}
      <select value={value} onChange={(e) => change(e.target.value)}>
        {["1", "2", "3", "4", "5"].map((n) => (
          <option key={n} value={n}>
            {n}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <form className="composer__row" onSubmit={submit}>
      <label className="inline-control">
        Risk
        <input required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      {score("Likelihood", likelihood, setLikelihood)}
      {score("Impact", impact, setImpact)}
      <label className="inline-control">
        About
        <select value={about} onChange={(e) => setAbout(e.target.value)}>
          <option value="">Nothing in particular</option>
          {(options.data ?? []).map((o) => (
            <option key={`${o.kind}|${o.ref}`} value={`${o.kind}|${o.ref}`}>
              {o.kind}: {o.label}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Response
        <input maxLength={2000} value={mitigation} onChange={(e) => setMitigation(e.target.value)} />
      </label>
      <button type="submit" disabled={send.isPending}>
        Add risk
      </button>
    </form>
  );
}

export function RisksPage() {
  const risks = useApi<Risk[]>(RISKS_PATH);
  const send = useSend();

  return (
    <section className="page-wrap">
      <PageHeader title="Risk register" description="What could go wrong, how bad it would be, who owns it and when it is looked at again." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="Risks">
        <Loaded query={risks}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No risk recorded yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((r) => (
                  <Row key={`${r.id}:${r.review_by}`} risk={r} send={send} />
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
      <Panel title="Add a risk">
        <NewRisk send={send} />
      </Panel>
    </section>
  );
}
