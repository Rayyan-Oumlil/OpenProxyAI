import { useState } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

type Asset = { asset_type: string; asset_id: string; name: string; owner: string | null; review_by: string | null };

const TYPES: Record<string, string> = { model: "Model", agent: "Agent", mcp_server: "Tool server", api_key: "API key" };

function Row({ asset, send }: { asset: Asset; send: ReturnType<typeof useSend> }) {
  const [date, setDate] = useState(asset.review_by ?? "");
  return (
    <li className="composer__row">
      <strong>{asset.name}</strong>
      <span className="trace-note">
        {TYPES[asset.asset_type] ?? asset.asset_type} · {asset.owner ?? "No owner"}
      </span>
      <label className="inline-control">
        Review by
        <input type="date" aria-label={`Review ${asset.name} by`} value={date} onChange={(e) => setDate(e.target.value)} />
      </label>
      <button type="button" aria-label={`Save the review date of ${asset.name}`} disabled={!date || send.isPending}
        onClick={() => send.mutate({ method: "put", path: "/api/v1/governance/reviews", body: { asset_type: asset.asset_type, asset_id: asset.asset_id, review_by: date } })}>
        Save
      </button>
    </li>
  );
}

export function GovernancePage() {
  const assets = useApi<Asset[]>("/api/v1/governance/assets");
  const send = useSend();

  return (
    <section className="page-wrap">
      <PageHeader title="Governance center" description="Who answers for each model, agent, tool server and key. Saving a date makes you its owner." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="AI assets">
        <Loaded query={assets}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No asset yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((a) => (
                  <Row key={`${a.asset_type}:${a.asset_id}`} asset={a} send={send} />
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
    </section>
  );
}
