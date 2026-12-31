import { Link } from "react-router-dom";

import type { CacheAnalyticsResponse, PolicyConfigResponse, ProviderKeyResponse, QualitySignal, Rating, RoutingMode } from "../../api/types";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatNumber } from "../../lib/utils";
import { useAuth } from "../../state/AuthContext";
import { RoutingPreview } from "../policy/RoutingPreview";
import { summarize } from "../providers/health";

type RoutingPolicy = PolicyConfigResponse & { routing_mode?: RoutingMode; max_risk_rating?: Rating; routing_quality_signal?: QualitySignal };

const MODES: Record<RoutingMode, string> = {
  off: "Off: callers get the model they ask for",
  log_only: "Preview: records what would change, refuses nothing",
  enforce: "Enforced: only models cleared for the data may serve it",
};

const RISKS: Record<Rating, string> = { low: "Low risk only", medium: "Up to medium risk", high: "Any risk" };

function RoutingFacts({ policy }: { policy: RoutingPolicy }) {
  return (
    <dl className="facts">
      <div>
        <dt>Routing by data class</dt>
        <dd>{MODES[policy.routing_mode ?? "off"]}</dd>
      </div>
      <div>
        <dt>Highest risk rating allowed</dt>
        <dd>{RISKS[policy.max_risk_rating ?? "high"]}</dd>
      </div>
      <div>
        <dt>Answer quality feedback</dt>
        <dd>{policy.routing_quality_signal === "feedback" ? "Used to choose between cleared models" : "Not used"}</dd>
      </div>
    </dl>
  );
}

export function RoutingPage() {
  const { token } = useAuth();
  const policy = useApi<RoutingPolicy>("/api/v1/organizations/current/policy");
  const keys = useApi<ProviderKeyResponse[]>("/api/v1/provider-keys");
  const cache = useApi<CacheAnalyticsResponse>("/api/v1/analytics/cache?period_days=30");

  return (
    <section className="page-wrap">
      <PageHeader
        title="Routing and caching"
        description="Which model serves a request, and what is reused."
        actions={
          <Link to="/policy" className="btn-link btn-link--primary">
            Edit in Policy
          </Link>
        }
      />
      <div className="split">
        <Panel title="Routing">
          <Loaded query={policy}>{(data) => <RoutingFacts policy={data} />}</Loaded>
        </Panel>
        <Panel title="Provider health" action={<Link to="/provider-health">Details</Link>}>
          <Loaded query={keys}>
            {(data) => {
              const s = summarize(data, keys.dataUpdatedAt);
              return (
                <p>
                  {formatNumber(s.healthy)} healthy, {formatNumber(s.degraded)} degraded, {formatNumber(s.down)} down, {formatNumber(s.unknown)} not checked. A failing key is
                  skipped until it recovers.
                </p>
              );
            }}
          </Loaded>
        </Panel>
      </div>
      <Panel title="Response cache, last 30 days">
        <Loaded query={cache}>
          {(c) => (
            <p>
              {formatNumber(c.exact_hits)} exact matches, {formatNumber(c.semantic_hits)} by similar meaning, {formatNumber(c.misses)} not found. The cache is switched on in the server
              configuration, not here.
            </p>
          )}
        </Loaded>
      </Panel>
      {token ? <RoutingPreview token={token} unsaved={false} /> : null}
      <p className="trace-note">A table of per-model fallbacks is not editable here yet.</p>
    </section>
  );
}
