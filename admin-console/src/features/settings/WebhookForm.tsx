import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { useAuth } from "../../state/AuthContext";

export interface WebhookConfig {
  url: string;
  events: string[];
  enabled: boolean;
}

const EVENTS = [
  { value: "policy.violation", label: "A request breaks the policy" },
  { value: "budget.alert", label: "A budget is running out" },
  { value: "alert.firing", label: "An alert rule fires" },
];

export function WebhookForm({ path, config }: { path: string; config: WebhookConfig }) {
  const { token } = useAuth();
  const client = useQueryClient();
  const [url, setUrl] = useState(config.url);
  const [events, setEvents] = useState(config.events);
  const [enabled, setEnabled] = useState(config.url ? config.enabled : true);
  const [secret, setSecret] = useState("");

  const save = useMutation({
    mutationFn: () => apiClient.patch<WebhookConfig>(path, { url, events, enabled, secret }, token!),
    onSuccess: () => {
      setSecret("");
      toast.success("Webhook saved");
      return client.invalidateQueries({ queryKey: ["api", path] });
    },
  });

  const test = useMutation({
    mutationFn: () => apiClient.post<{ status: string; http_status: number | null }>(`${path}/test`, {}, token!),
    onSettled: () => client.invalidateQueries({ queryKey: ["api"] }), // the test shows in the deliveries below
  });
  const testResult = test.data
    ? test.data.status === "delivered"
      ? "The test event was delivered."
      : `The test event was not accepted${test.data.http_status ? ` (HTTP ${test.data.http_status})` : ""}.`
    : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  const toggle = (value: string) => setEvents((current) => (current.includes(value) ? current.filter((e) => e !== value) : [...current, value]));

  return (
    <form className="stack" onSubmit={submit}>
      <label className="inline-control">
        URL (https)
        <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
      </label>
      <label className="inline-control">
        Signing secret
        <input type="password" autoComplete="new-password" value={secret} onChange={(e) => setSecret(e.target.value)} />
      </label>
      <p className="trace-note">The saved secret is never shown. Saving replaces it, so type it each time.</p>
      <fieldset className="stack">
        <legend>Send when</legend>
        {EVENTS.map((event) => (
          <label key={event.value} className="row-actions">
            <input type="checkbox" checked={events.includes(event.value)} onChange={() => toggle(event.value)} />
            {event.label}
          </label>
        ))}
      </fieldset>
      <label className="row-actions">
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Deliveries on
      </label>
      {save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "Could not save the webhook"}</p> : null}
      <div className="row-actions">
        <button type="submit" disabled={!url.trim() || !secret.trim() || save.isPending}>
          Save webhook
        </button>
        {config.url ? (
          <button type="button" className="btn-outline" onClick={() => test.mutate()} disabled={test.isPending}>
            Send a test event
          </button>
        ) : null}
      </div>
      {testResult ? <p role="status">{testResult}</p> : null}
      {test.isError ? <p role="alert">{test.error instanceof Error ? test.error.message : "Could not send the test event"}</p> : null}
    </form>
  );
}
