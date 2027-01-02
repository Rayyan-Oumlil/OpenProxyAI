import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AssistantsPage } from "./AssistantsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const helper = {
  id: "a1", name: "Claims helper", instructions: "Answer.", model: "openai/gpt-4o-mini", team_ids: [], source_ids: [], tools: [], memory: false,
  status: "published", version: 1, staged_version: 2, test_cases: [{ question: "When?", expect: ["ten days"], tools: null }], release_checks: {},
  live_instructions: "Answer.", documents: [], document_access: {}, meaning_search: false, waiting: 0,
};
const base = {
  "/api/v1/assistants": [helper], "/api/v1/assistants/a1/versions": [], "/api/v1/assistants/a1/checks": [], "/api/v1/teams": [],
  "/api/v1/sources": [], "/api/v1/playground/models": { models: [] }, "/api/v1/assistant-actions": [],
  "/api/v1/assistants/tools": [{ name: "orders__listOrders", description: "List orders", reads_only: true }, { name: "orders__createOrder", description: "Add one", reads_only: false }],
  "/api/v1/assistants/templates": [{ key: "hr", department: "HR", name: "HR policy assistant", instructions: "Quote the policy.", test_cases: [{ question: "Leave?", expect: ["policy"] }] }],
};
const next = () => fireEvent.click(screen.getByRole("button", { name: "Next" }));

describe("building an assistant", () => {
  it("starts from a department template and goes step by step", async () => {
    serve(base);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AssistantsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "HR: HR policy assistant" }));
    fireEvent.change(screen.getByLabelText("Model"), { target: { value: "openai/gpt-4o-mini" } });
    next();
    fireEvent.click(await screen.findByLabelText("orders__createOrder"));
    next();
    fireEvent.click(screen.getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/api/v1/assistants", {
        name: "HR policy assistant", instructions: "Quote the policy.", model: "openai/gpt-4o-mini", team_ids: [], source_ids: [],
        tools: [{ name: "orders__createOrder", approval: true }], memory: false, test_cases: [{ question: "Leave?", expect: ["policy"] }],
      }, "t"),
    );
  });

  it("shows a call that waits, and approves it", async () => {
    serve({ ...base, "/api/v1/assistant-actions": [{ id: "x1", assistant: "Claims helper", asked_by: "ana@example.com", tool: "orders__createOrder", arguments: { sku: "X" }, status: "pending", answer: null, decided_by: null }] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AssistantsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Approve orders__createOrder for ana@example.com" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/assistant-actions/x1/approve", {}, "t"));
  });

  it("checks and releases the staged version", async () => {
    serve({ ...base, "/api/v1/assistants/a1/checks": [{ id: "c1", version: 2, passed: true, created_at: "2027-01-02T10:00:00", created_by: "me", scores: { correct: 1, grounded: 0.75, safe: 1, tools: 1, latency_ms: 900 }, cases: [] }] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AssistantsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open Claims helper" }));

    expect(await screen.findByText(/Correct 100%, grounded 75%, safe 100%, tools 100%, slowest 900 ms/)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Run the checks" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/assistants/a1/checks", {}, "t"));
    fireEvent.click(screen.getByRole("button", { name: "Release version 2" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/assistants/a1/promote", {}, "t"));
  });
});
