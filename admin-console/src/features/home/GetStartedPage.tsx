import { Link } from "react-router-dom";

import { Panel } from "../../components/screen/Panel";
import { useApi } from "../../components/screen/useApi";
import { PageHeader } from "../../components/ui/PageHeader";
import { CreateFirstKey } from "./CreateFirstKey";
import { GatewaySnippet } from "./GatewaySnippet";

export const SETUP_PATH = "/api/v1/setup/progress";

type Progress = { has_provider_key: boolean; has_api_key: boolean; has_request: boolean };

export function GetStartedPage() {
  const progress = useApi<Progress>(SETUP_PATH);

  const steps = [
    { label: "Connect a provider", done: Boolean(progress.data?.has_provider_key), to: "/provider-keys" },
    { label: "Create a key", done: Boolean(progress.data?.has_api_key), to: "/api-keys" },
    { label: "Send a request", done: Boolean(progress.data?.has_request), to: "/playground" },
  ];
  const next = steps.findIndex((step) => !step.done);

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
      {progress.isError ? <p className="trace-note">The steps could not be checked, so they are shown as not done.</p> : null}
      <div className="split">
        <CreateFirstKey />
        <Panel title="Then point your app at the gateway">
          <GatewaySnippet />
        </Panel>
      </div>
    </section>
  );
}
