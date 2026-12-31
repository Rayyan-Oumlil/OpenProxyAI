import { useId, type ReactNode } from "react";
import { Link } from "react-router-dom";

import type { ApiKeyResponse } from "../../api/types";
import { Chip, type Tone } from "../../components/screen/Chip";
import { useApi } from "../../components/screen/useApi";
import { showSamples } from "../../samples";
import { CHANNEL_COVERAGE } from "../../sample-data/channels";
import { useSample } from "../../sample-data/useSample";
import { PageHeader } from "../../components/ui/PageHeader";
import type { McpServer } from "../mcp/types";

function Channel({ name, state, tone, children, links }: { name: string; state: string; tone: Tone; children: ReactNode; links?: { label: string; to: string }[] }) {
  const titleId = useId();
  return (
    <article className="panel stack" aria-labelledby={titleId}>
      <h3 id={titleId}>{name}</h3>
      <p>
        <Chip tone={tone}>{state}</Chip>
      </p>
      <p className="text-muted">{children}</p>
      {links ? (
        <div className="row-actions">
          {links.map((link) => (
            <Link key={link.to} to={link.to} className="btn-link">
              {link.label}
            </Link>
          ))}
        </div>
      ) : null}
    </article>
  );
}

const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

export function ChannelsPage() {
  const keys = useApi<ApiKeyResponse[]>("/api/v1/api-keys");
  const servers = useApi<McpServer[]>("/api/v1/mcp-servers");
  const [coverage] = useSample("channels", CHANNEL_COVERAGE);

  const connected =
    keys.data && servers.data
      ? `${plural(keys.data.filter((k) => k.is_active).length, "active key")}, ${plural(servers.data.filter((s) => s.is_active).length, "tool server")}`
      : keys.isError || servers.isError
        ? "Could not be checked"
        : "Checking…";

  return (
    <section className="page-wrap">
      <PageHeader title="Channels" description="The ways AI traffic reaches the gateway, and who is covered." />
      <div className="card-grid">
        <Channel name="API and MCP" state={connected} tone="soft" links={[{ label: "API keys", to: "/api-keys" }, { label: "MCP servers", to: "/mcp-servers" }]}>
          Apps and agents, under the same rules.
        </Channel>
        <Channel name="Company chat" state="Available" tone="ok" links={[{ label: "Open", to: "/conversations" }]}>
          The place for people to ask questions, with the same rules and logs.
        </Channel>
        {showSamples() ? (
          <>
            <Channel name="Browser extension" state={`${coverage.extension_computers} of ${coverage.computers} computers`} tone="warn" links={[{ label: "See what employees see", to: "/employee-view" }]}>
              Sees AI websites. Shows nudges, warnings and blocks.
            </Channel>
            <Channel name="VS Code extension" state={`${coverage.ide_developers} developers`} tone="ok">
              Routes coding assistants through the gateway and collects their feedback.
            </Channel>
          </>
        ) : null}
      </div>
    </section>
  );
}
