import { useId } from "react";
import { Link } from "react-router-dom";

import { formatNumber } from "../../lib/utils";
import type { Checkpoint } from "./homeData";

const OUTCOMES = [
  { key: "passed", label: "Passed", tone: "ok", note: "Sent to an allowed model" },
  { key: "flagged", label: "Flagged", tone: "warn", note: "Sent, and logged for review" },
  { key: "stopped", label: "Stopped", tone: "err", note: "Never reached a provider" },
  { key: "failed", label: "Failed", tone: "neutral", note: "The provider returned an error" },
] as const;

/** The logs, narrowed to one outcome over the same days as the figure that was clicked. */
export const logsLink = (result: string, since: string): string => `/logs?result=${result}&start_date=${since}`;

export function CheckpointPanel({ counts, since, periodDays }: { counts: Checkpoint; since: string; periodDays: number }) {
  const titleId = useId();
  return (
    <section className="checkpoint" aria-labelledby={titleId}>
      <h2 id={titleId}>
        {formatNumber(counts.total)} requests reached the checkpoint
      </h2>
      <p className="checkpoint__note">Last {periodDays} days</p>
      <div className="checkpoint__grid">
        {OUTCOMES.map((outcome) => (
          <div key={outcome.key} className="checkpoint__col" data-tone={outcome.tone}>
            <strong className="checkpoint__value">
              <Link className="num-link" to={logsLink(outcome.key, since)}>
                {formatNumber(counts[outcome.key])}
              </Link>
            </strong>
            <span>{outcome.label}</span>
            <span className="checkpoint__note">{outcome.note}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
