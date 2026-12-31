import { useApi } from "../../components/screen/useApi";
import { Loaded } from "../../components/screen/Loaded";
import { Panel } from "../../components/screen/Panel";
import { PageHeader } from "../../components/ui/PageHeader";
import { WebhookDeliveries } from "./WebhookDeliveries";
import { WebhookForm, type WebhookConfig } from "./WebhookForm";

export const WEBHOOKS_PATH = "/api/v1/organizations/current/webhooks";

export function IntegrationsPage() {
  const webhook = useApi<WebhookConfig>(WEBHOOKS_PATH);

  return (
    <section className="page-wrap">
      <PageHeader title="Integrations" description="Send policy and budget events to your own systems." />
      <Panel title="Webhook">
        <Loaded query={webhook}>{(config) => <WebhookForm path={WEBHOOKS_PATH} config={config} />}</Loaded>
      </Panel>
      <WebhookDeliveries path={`${WEBHOOKS_PATH}/deliveries`} />
      <p className="trace-note">Sending logs to a SIEM is set up in the server configuration.</p>
    </section>
  );
}
