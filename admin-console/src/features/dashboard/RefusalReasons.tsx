import type { PolicyAnalyticsResponse } from "../../api/types";
import { formatNumber } from "../../lib/utils";

interface Reason {
  label: string;
  count: number;
}

export function reasonLabel(code: string): string {
  const words = code.replaceAll("_", " ").replaceAll(":", ": ").replace(/\bpii\b/g, "PII");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Refusals by reason. Whatever the policy summary cannot explain is shown, so the rows add up to the tile. */
export function refusalReasons(summary: PolicyAnalyticsResponse, blocked: number): Reason[] {
  const known = summary.by_reason
    .filter((r) => r.action === "block")
    .map((r) => ({ label: reasonLabel(r.reason_code), count: r.count }))
    .sort((a, b) => b.count - a.count);
  const unexplained = blocked - known.reduce((sum, r) => sum + r.count, 0);
  return unexplained > 0 ? [...known, { label: "No recorded reason", count: unexplained }] : known;
}

interface RefusalReasonsProps {
  summary: PolicyAnalyticsResponse | undefined;
  failed: boolean;
  blocked: number;
}

export function RefusalReasons({ summary, failed, blocked }: RefusalReasonsProps) {
  const reasons = summary ? refusalReasons(summary, blocked) : [];
  const largest = Math.max(1, ...reasons.map((r) => r.count));

  return (
    <section className="surface-panel" aria-labelledby="refusals-title">
      <h2 id="refusals-title" className="section-title-mb">Why requests were refused</h2>
      {failed ? (
        <p className="trace-note" role="alert">Unable to load refusal reasons.</p>
      ) : !summary ? (
        <p className="trace-note">Loading refusal reasons...</p>
      ) : reasons.length === 0 ? (
        <p className="trace-note">Nothing was refused in this period.</p>
      ) : (
        <ul className="reason-list">
          {reasons.map((r) => (
            <li key={r.label} className="reason-list__row">
              <span>{r.label}</span>
              <strong>{formatNumber(r.count)}</strong>
              <span className="reason-list__bar" style={{ width: `${(r.count / largest) * 100}%` }} aria-hidden="true" />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
