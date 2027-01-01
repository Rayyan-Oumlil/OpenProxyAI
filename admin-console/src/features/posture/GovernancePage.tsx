import { useState } from "react";

import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { useSend } from "../review/send";

type Asset = {
  asset_type: string;
  asset_id: string;
  name: string;
  owner: string | null;
  review_by: string | null;
  purpose?: string;
  risk_rating?: string | null;
  risk_assessed?: boolean;
  validation_state?: string;
  validated_by?: string | null;
};

const TYPES: Record<string, string> = { model: "Model", agent: "Agent", mcp_server: "Tool server", api_key: "API key" };
const VALIDATION: Record<string, string> = { not_validated: "Not validated", in_validation: "In validation", validated: "Validated", rejected: "Rejected" };

function Row({ asset, send }: { asset: Asset; send: ReturnType<typeof useSend> }) {
  const saved = {
    review_by: asset.review_by ?? "",
    purpose: asset.purpose ?? "",
    risk_rating: asset.risk_assessed ? (asset.risk_rating ?? "") : "",
    validation_state: asset.validation_state ?? "not_validated",
  };
  const [draft, setDraft] = useState(saved);
  const set = (field: keyof typeof saved) => (value: string) => setDraft({ ...draft, [field]: value });
  const changed = Object.fromEntries(Object.entries(draft).filter(([field, value]) => value && value !== saved[field as keyof typeof saved]));

  return (
    <li className="composer__row">
      <strong>{asset.name}</strong>
      <span className="trace-note">
        {TYPES[asset.asset_type] ?? asset.asset_type} · {asset.owner ?? "No owner"}
        {asset.validated_by ? ` · validated by ${asset.validated_by}` : ""}
      </span>
      <label className="inline-control">
        Purpose
        <input aria-label={`Purpose of ${asset.name}`} maxLength={500} value={draft.purpose} onChange={(e) => set("purpose")(e.target.value)} />
      </label>
      <label className="inline-control">
        Risk
        <select aria-label={`Risk rating of ${asset.name}`} value={draft.risk_rating} onChange={(e) => set("risk_rating")(e.target.value)}>
          <option value="">Not assessed</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
        </select>
      </label>
      <label className="inline-control">
        Validation
        <select aria-label={`Validation of ${asset.name}`} value={draft.validation_state} onChange={(e) => set("validation_state")(e.target.value)}>
          {Object.entries(VALIDATION).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="inline-control">
        Review by
        <input type="date" aria-label={`Review ${asset.name} by`} value={draft.review_by} onChange={(e) => set("review_by")(e.target.value)} />
      </label>
      <button type="button" aria-label={`Save the record of ${asset.name}`} disabled={Object.keys(changed).length === 0 || send.isPending}
        onClick={() => send.mutate({ method: "put", path: "/api/v1/governance/reviews", body: { asset_type: asset.asset_type, asset_id: asset.asset_id, ...changed } })}>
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
      <PageHeader title="Governance center" description="Who answers for each model, agent, tool server and key, what it is for and whether it was checked." />
      {send.isError ? <p role="alert">{send.error instanceof Error ? send.error.message : "That did not work"}</p> : null}
      <Panel title="AI assets">
        <p className="trace-note">A first save makes you the owner. A model&apos;s risk rating is also the one routing uses.</p>
        <Loaded query={assets}>
          {(rows) =>
            rows.length === 0 ? (
              <p className="trace-note">No asset yet.</p>
            ) : (
              <ul className="stack-form">
                {rows.map((a) => (
                  <Row key={`${a.asset_type}:${a.asset_id}:${a.review_by}:${a.validation_state}`} asset={a} send={send} />
                ))}
              </ul>
            )
          }
        </Loaded>
      </Panel>
    </section>
  );
}
