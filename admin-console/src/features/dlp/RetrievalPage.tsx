import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";

type Report = { days: number; by_reason: Record<string, number>; recent: { chunk_id: string; reason: string; created_at: string }[] };

const REASONS: Record<string, string> = {
  not_for_this_reader: "Not for this reader",
  hidden_instruction: "Hidden instruction",
  protected_content: "Protected content",
};

export function RetrievalPage() {
  const report = useApi<Report>("/api/v1/dlp/retrieval-checks");

  return (
    <section className="page-wrap">
      <PageHeader
        title="RAG protection"
        description="Your retrieval pipeline sends its chunks to POST /v1/guard/chunks with a gateway key, and gets back only the ones that may go in a prompt."
      />
      <Loaded query={report}>
        {(data) => (
          <>
            <Panel title={`Kept out in the last ${data.days} days`}>
              {Object.keys(data.by_reason).length === 0 ? (
                <p className="trace-note">Nothing has been kept out.</p>
              ) : (
                <ul className="stack-form">
                  {Object.entries(data.by_reason).map(([reason, count]) => (
                    <li key={reason} className="row-actions">
                      <strong>{count}</strong>
                      <span>{REASONS[reason] ?? reason}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
            <Panel title="Latest">
              <ul className="stack-form">
                {data.recent.map((e, i) => (
                  <li key={`${e.chunk_id}:${i}`} className="row-actions">
                    <strong>{e.chunk_id}</strong>
                    <span>{REASONS[e.reason] ?? e.reason}</span>
                    <span className="trace-note">{e.created_at.slice(0, 16).replace("T", " ")}</span>
                  </li>
                ))}
              </ul>
            </Panel>
          </>
        )}
      </Loaded>
    </section>
  );
}
