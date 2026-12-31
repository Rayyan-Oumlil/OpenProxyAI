import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../../test/screen";
import { GetStartedPage } from "../home/GetStartedPage";
import { CompanySignInPage } from "./CompanySignInPage";
import { DataPrivacyPage } from "./DataPrivacyPage";
import { IntegrationsPage } from "./IntegrationsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const connections = [{ id: "c1", provider_name: "Okta", protocol: "oidc", domain_hint: "northwind.example", is_active: true }];

describe("CompanySignInPage", () => {
  it("lists connections and removes one only after confirming", async () => {
    serve({ "/api/v1/sso/connections": connections });
    const del = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    renderScreen(
      <ConfirmProvider>
        <CompanySignInPage />
      </ConfirmProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Remove Okta" }));
    expect(del).not.toHaveBeenCalled();
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Remove connection" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("/api/v1/sso/connections/c1", "t"));
  });

  it("creates an OpenID Connect connection with what was typed", async () => {
    serve({ "/api/v1/sso/connections": [] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(
      <ConfirmProvider>
        <CompanySignInPage />
      </ConfirmProvider>,
    );
    const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    type("Name", "Okta");
    type("Issuer URL", "https://id.example");
    type("Client ID", "abc");
    type("Client secret", "test-value");
    fireEvent.click(screen.getByRole("button", { name: "Add connection" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(
        "/api/v1/sso/connections",
        { protocol: "oidc", provider_name: "Okta", domain_hint: null, issuer_url: "https://id.example", client_id: "abc", client_secret: "test-value" },
        "t",
      ),
    );
  });
});

describe("IntegrationsPage", () => {
  const webhook = { url: "https://hooks.example/a", events: ["budget.alert"], enabled: true };

  it("will not save without the signing secret, which saving replaces", async () => {
    serve({ "/api/v1/organizations/current/webhooks/deliveries": { items: [], total: 0 }, "/api/v1/organizations/current/webhooks": webhook });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue(webhook);
    renderScreen(<IntegrationsPage />);
    const save = (await screen.findByRole("button", { name: "Save webhook" })) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Signing secret"), { target: { value: "test-value" } });
    fireEvent.click(save);
    await waitFor(() =>
      expect(patch).toHaveBeenCalledWith("/api/v1/organizations/current/webhooks", { ...webhook, secret: "test-value" }, "t"),
    );
  });
});

describe("DataPrivacyPage", () => {
  it("states what is kept according to the saved settings", async () => {
    serve({
      "/api/v1/organizations/current/policy": { payload_capture_sample_rate: 0, response_pii_redact: true, conversations_enabled: false },
      "/api/v1/organizations/current": { data_region: "eu" },
    });
    renderScreen(<DataPrivacyPage />);
    expect(await screen.findByText("Not stored")).not.toBeNull();
    expect(screen.getByText("Europe")).not.toBeNull();
  });

  it("shows how long the gateway keeps logs, stored prompts and idle conversations", async () => {
    serve({ "/api/v1/organizations/current/policy": {}, "/api/v1/organizations/current": {}, "/api/v1/organizations/current/retention": { request_log_days: 365, stored_prompt_days: 365, idle_conversation_days: 365 } });
    renderScreen(<DataPrivacyPage />);
    await waitFor(() => expect(screen.getAllByText("365 days")).toHaveLength(3));
  });
});

describe("GetStartedPage", () => {
  it("marks the steps already done and creates a key that is shown once", async () => {
    serve({
      "/api/v1/provider-keys": [{ id: "p1" }],
      "/api/v1/api-keys": [],
      "/api/v1/analytics/logs": { total: 0 },
      "/api/v1/teams": [],
    });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ key: "sk-op-shown-once" });
    renderScreen(<GetStartedPage />);
    const steps = await screen.findByRole("list", { name: "Setup steps" });
    await waitFor(() => expect(within(steps).getByText(/Connect a provider/).closest("li")!.getAttribute("data-done")).toBe("true"));
    fireEvent.change(screen.getByLabelText("Key name"), { target: { value: "Support assistant" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByDisplayValue("sk-op-shown-once")).not.toBeNull();
    expect(post).toHaveBeenCalledWith("/api/v1/api-keys", { name: "Support assistant", permissions: ["proxy:llm"], expires_at: null, team_id: null }, "t");
  });
});
