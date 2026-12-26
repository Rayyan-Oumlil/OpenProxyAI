import { useState } from "react";

import type { CostByKey, CostByTeam } from "../../api/types";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { cn, formatCost, formatNumber } from "../../lib/utils";

const TEAM_COLUMNS: Column<CostByTeam>[] = [
  { key: "team", header: "Team", cell: (t) => t.name },
  { key: "requests", header: "Requests", align: "right", mono: true, cell: (t) => formatNumber(t.requests) },
  { key: "cost", header: "Cost", align: "right", mono: true, cell: (t) => formatCost(t.cost_usd) },
];

const KEY_COLUMNS: Column<CostByKey>[] = [
  { key: "key", header: "API key", cell: (k) => k.name ?? "Unnamed" },
  { key: "prefix", header: "Prefix", mono: true, cell: (k) => k.key_prefix },
  { key: "requests", header: "Requests", align: "right", mono: true, cell: (k) => formatNumber(k.requests) },
  { key: "tokens", header: "Tokens", align: "right", mono: true, cell: (k) => formatNumber(k.tokens) },
  { key: "cost", header: "Cost", align: "right", mono: true, cell: (k) => formatCost(k.cost_usd) },
];

interface CostBreakdownProps {
  byKey: CostByKey[];
  byTeam: CostByTeam[];
}

type View = "key" | "team";

export function CostBreakdown({ byKey, byTeam }: CostBreakdownProps) {
  const [selected, setSelected] = useState<View>("key");
  const views = [
    { id: "key" as const, label: "By API key", rows: byKey.length },
    { id: "team" as const, label: "By team", rows: byTeam.length },
  ].filter((v) => v.rows > 0);
  if (views.length === 0) return null;
  const view = views.some((v) => v.id === selected) ? selected : views[0].id;
  const empty = { title: "No spend", detail: "" };

  return (
    <section className="surface-panel" aria-labelledby="cost-title">
      <div className="panel-head">
        <h2 id="cost-title" className="section-title">Where the money went</h2>
        <div className="dash-periods" role="group" aria-label="Group cost">
          {views.map((v) => (
            <button key={v.id} type="button" onClick={() => setSelected(v.id)} aria-pressed={view === v.id} className={cn("btn-period", view === v.id ? "btn-period-active" : "btn-period-inactive")}>
              {v.label}
            </button>
          ))}
        </div>
      </div>
      {view === "key" ? <DataTable caption="Cost by API key" columns={KEY_COLUMNS} rows={byKey} getRowId={(k) => k.api_key_id} empty={empty} density="compact" /> : null}
      {view === "team" ? <DataTable caption="Cost by team" columns={TEAM_COLUMNS} rows={byTeam} getRowId={(t) => t.team_id} empty={empty} density="compact" /> : null}
    </section>
  );
}
