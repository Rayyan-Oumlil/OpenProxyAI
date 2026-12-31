import { Link } from "react-router-dom";

import type { ApiKeyResponse, Page, ProviderKeyResponse, RequestLogItem } from "../../api/types";
import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { CreateFirstKey } from "./CreateFirstKey";
import { GatewaySnippet } from "./GatewaySnippet";

export function GetStartedPage() {
  const providers = useApi<ProviderKeyResponse[]>("/api/v1/provider-keys");
  const keys = useApi<ApiKeyResponse[]>("/api/v1/api-keys");
  const logs = useApi<Page<RequestLogItem>>("/api/v1/analytics/logs?page=1&page_size=1");

  const steps = [
    { label: "Connect a provider", done: Boolean(providers.data?.length), to: "/provider-keys" },
    { label: "Create a key", done: Boolean(keys.data?.length), to: "/api-keys" },
    { label: "Send a request", done: Boolean(logs.data?.total), to: "/playground" },
  ];
  const next = steps.findIndex((step) => !step.done);
  const unchecked = providers.isError || keys.isError || logs.isError;

  return (
    <section className="page-wrap">
      <PageHeader
        title="Get started"
        description="Three steps from an empty account to your first checked request."
        actions={
          <Link to="/" className="btn-link">
            Skip to Home
          </Link>
        }
      />
      <ol className="steps" aria-label="Setup steps">
        {steps.map((step, i) => (
          <li key={step.label} data-done={step.done || undefined} aria-current={i === next ? "step" : undefined}>
            {step.done ? "✓" : i + 1} <Link to={step.to}>{step.label}</Link>
          </li>
        ))}
      </ol>
      {unchecked ? <p className="trace-note">Some steps could not be checked, so they are shown as not done.</p> : null}
      <div className="split">
        <CreateFirstKey />
        <Panel title="Then point your app at the gateway">
          <GatewaySnippet />
        </Panel>
      </div>
    </section>
  );
}
