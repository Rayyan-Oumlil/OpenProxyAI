import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../../test/screen";
import { CustomRules } from "./CustomRules";
import { IncidentsPage } from "./IncidentsPage";
import { RulePage } from "./RulePage";
import { RulesPage } from "./RulesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const INCIDENTS = "/api/v1/dlp/incidents";
const incident = (id: string, rule: string, action: string, state = "open") => ({
  id, log_id: "log-1", rule_name: rule, person: "ada@example.com", channel: "api", severity: "high", action_taken: action, state,
  excerpt_masked: "ship [REDACTED] today", note: null, created_at: "2026-12-30T08:00:00Z",
});
const list = { items: [incident("i1", "Code names", "block"), incident("i2", "Blocked keyword", "monitor", "closed")], total: 2 };

const policy = {
  enforcement_mode: "log_only",
  allowed_models: [],
  blocked_keywords: ["titan"],
  pii_detection_enabled: true,
  pii_entities: ["ssn"],
  prompt_injection_detection_enabled: false,
  response_pii_redact: false,
};

describe("IncidentsPage", () => {
  it("lists what was caught, by whom, and where its review stands", async () => {
    serve({ [INCIDENTS]: list });
    renderScreen(<IncidentsPage />);
    const row = (await screen.findByText("Code names")).closest("tr")!;
    expect(within(row).getByText("ada@example.com")).not.toBeNull();
    expect(within(row).getByText("Stopped")).not.toBeNull();
    expect(within(row).getByText("Open")).not.toBeNull();
  });

  it("opens one over the list and saves its review", async () => {
    serve({ [INCIDENTS]: list, [`${INCIDENTS}/i1`]: list.items[0] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(<IncidentsPage />, "/incidents/i1", "/incidents/:id");
    const panel = await screen.findByRole("dialog");
    expect(await within(panel).findByText("ship [REDACTED] today")).not.toBeNull();
    expect(within(panel).getByRole("link", { name: "Open full trace" }).getAttribute("href")).toBe("/logs/log-1");
    fireEvent.click(within(panel).getByRole("button", { name: "Close incident" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(`${INCIDENTS}/i1`, { state: "closed" }, "t"));
  });
});

describe("RulesPage", () => {
  it("shows what each rule does under the current policy", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(
      <ConfirmProvider>
        <RulesPage />
      </ConfirmProvider>,
    );
    const checks = await screen.findByRole("table", { name: "Policy checks" });
    const row = within(checks).getByText("Personal data").closest("tr")!;
    expect(within(row).getByText("Log only")).not.toBeNull();
  });

  it("tries a sentence against the real policy", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({
      verdict: "would_block_if_enforced",
      data_class: { class: "secret", entities: ["ssn"] },
      policy: { explanation: "The prompt holds a Social Security number.", triggered_rules: ["ssn"] },
    });
    renderScreen(
      <ConfirmProvider>
        <RulesPage />
      </ConfirmProvider>,
    );
    fireEvent.change(await screen.findByRole("textbox", { name: "Sentence to test" }), { target: { value: "My SSN is 123-45-6789" } });
    fireEvent.click(screen.getByRole("button", { name: "Test" }));
    expect(await screen.findByText("Sent today, stopped if enforced")).not.toBeNull();
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/api/v1/policy/preview", { model: "openai/gpt-4o-mini", messages: [{ role: "user", content: "My SSN is 123-45-6789" }] }, "t"),
    );
  });
});

describe("CustomRules", () => {
  const RULES = "/api/v1/dlp/rules";
  const rule = { id: "r1", name: "Code names", kind: "words", config: { words: ["falcon", "owl"] }, applies_to: "prompts", action: "mask", enabled: true };
  const show = () =>
    renderScreen(
      <ConfirmProvider>
        <CustomRules />
      </ConfirmProvider>,
    );

  it("lists the organization's rules and adds one", async () => {
    serve({ [RULES]: [rule] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    show();
    expect(await screen.findByText("2 words or names")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Clients" } });
    fireEvent.change(screen.getByLabelText("Words, separated by commas"), { target: { value: "Northwind, Contoso" } });
    fireEvent.change(screen.getByLabelText("Then"), { target: { value: "block" } });
    fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(RULES, { name: "Clients", kind: "words", config: { words: ["Northwind", "Contoso"] }, action: "block", applies_to: "prompts" }, "t"),
    );
  });

  it("turns a rule off and deletes it after confirming", async () => {
    serve({ [RULES]: [rule] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    const del = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Turn off Code names" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(`${RULES}/r1`, { enabled: false }, "t"));
    fireEvent.click(screen.getByRole("button", { name: "Delete Code names" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete rule" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith(`${RULES}/r1`, "t"));
  });
});

describe("RulePage", () => {
  it("shows one rule's settings and where to change them", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(<RulePage />, "/rules/blocked-words", "/rules/:ruleId");
    expect(await screen.findByRole("heading", { level: 1, name: "Blocked keywords" })).not.toBeNull();
    expect(screen.getByText("titan")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Edit in Policy" }).getAttribute("href")).toBe("/policy");
  });

  it("says so when there is no such rule", async () => {
    serve({ "/api/v1/organizations/current/policy": policy });
    renderScreen(<RulePage />, "/rules/nope", "/rules/:ruleId");
    expect(await screen.findByText("No such rule")).not.toBeNull();
  });
});
