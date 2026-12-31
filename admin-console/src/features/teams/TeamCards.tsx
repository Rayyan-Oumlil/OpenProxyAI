import { Trash2, Users } from "lucide-react";

import type { CostByTeam, TeamResponse } from "../../api/types";
import { Chip } from "../../components/screen/Chip";
import { formatCost, formatDate, formatNumber } from "../../lib/utils";

interface TeamCardsProps {
  teams: TeamResponse[];
  /** Undefined while the figures are loading or could not be loaded. */
  spend: CostByTeam[] | undefined;
  onManage: (id: string) => void;
  onDelete: (id: string) => void;
}

export function TeamCards({ teams, spend, onManage, onDelete }: TeamCardsProps) {
  const spent = (id: string) => (spend ? formatCost(spend.find((row) => row.team_id === id)?.cost_usd ?? 0) : "Not loaded");

  return (
    <div className="card-grid">
      {teams.map((team) => (
        <article key={team.id} className="panel stack" aria-label={team.name}>
          <div className="panel__head">
            <h2>{team.name}</h2>
            <Chip tone="soft">{`${formatNumber(team.member_count)} ${team.member_count === 1 ? "member" : "members"}`}</Chip>
          </div>
          <dl className="facts">
            <div>
              <dt>Monthly budget</dt>
              <dd>{team.budget_monthly_usd != null ? formatCost(Number(team.budget_monthly_usd)) : "—"}</dd>
            </div>
            <div>
              <dt>Spent, 30 days</dt>
              <dd>{spent(team.id)}</dd>
            </div>
            <div>
              <dt>Created</dt>
              <dd>{formatDate(team.created_at)}</dd>
            </div>
          </dl>
          <div className="row-actions">
            <button type="button" className="btn-outline" aria-label={`Manage members of ${team.name}`} onClick={() => onManage(team.id)}>
              <Users size={14} aria-hidden /> Manage
            </button>
            <button type="button" className="btn-icon-only" aria-label={`Delete ${team.name}`} onClick={() => onDelete(team.id)}>
              <Trash2 size={14} className="text-accent-rose" aria-hidden />
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
