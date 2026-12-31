import type { UseQueryResult } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import type { PolicyConfigResponse } from "../../api/types";
import { Chip, type Tone } from "../../components/screen/Chip";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { useModules } from "../platform/useModules";
import { protections, type ProtectionState } from "./homeData";

export const STATE_TONES: Record<ProtectionState, Tone> = { Blocking: "ok", Masking: "soft", "Log only": "warn", Off: "neutral" };

export function ProtectionPanel({ policy, budget }: { policy: UseQueryResult<PolicyConfigResponse>; budget: string | null | undefined }) {
  const { has } = useModules();
  // The rule pages belong to DLP; without it the same setting is read on the policy page.
  const target = (to: string) => (to.startsWith("/rules") && !has("dlp") ? "/policy" : to);

  return (
    <Panel title="What is protecting you now" action={<Link to="/policy">Edit policy</Link>}>
      <Loaded query={policy}>
        {(data) => (
          <ul className="plain-list">
            {protections(data, budget).map((row) => (
              <li key={row.name}>
                <Link to={target(row.to)} className="row-link">
                  {row.name}
                </Link>
                <span className="plain-list__main text-muted">{row.detail}</span>
                <Chip tone={STATE_TONES[row.state]}>{row.state}</Chip>
              </li>
            ))}
          </ul>
        )}
      </Loaded>
    </Panel>
  );
}
