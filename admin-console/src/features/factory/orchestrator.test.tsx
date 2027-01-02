import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { OrchestratorPage } from "./OrchestratorPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const run = { id: "r1", task: "Summarise the claim.", state: "approval", budget_usd: 1, spent_usd: 0.002, error: null, created_at: "2026-12-30T09:00:00", steps: [{ name: "Reader", needs_approval: false, state: "done", output: "A water claim.", approved_by: null }, { name: "Writer", needs_approval: true, state: "waiting", output: null, approved_by: null }] };

describe("orchestrator", () => {
  it("approves the waiting step and starts a job", async () => {
    serve({ "/api/v1/orchestrations": [run], "/api/v1/assistants": [{ id: "a1", name: "Reader", status: "published" }, { id: "a2", name: "Draft only", status: "draft" }] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<OrchestratorPage />);
    expect(await screen.findByText("A water claim.")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Approve the next step" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/orchestrations/r1/approve", {}, "t"));

    expect(screen.queryByRole("option", { name: "Draft only" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Task"), { target: { value: "Draft a reply." } });
    fireEvent.change(await screen.findByLabelText("Add a step"), { target: { value: "a1" } });
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/orchestrations", { task: "Draft a reply.", budget_usd: 1, steps: [{ assistant_id: "a1", needs_approval: false }] }, "t"));
  });

  it("sets a condition, retries and a hand-over, and retries a failed job", async () => {
    serve({ "/api/v1/orchestrations": [{ ...run, state: "failed", error: "boom" }], "/api/v1/assistants": [{ id: "a1", name: "Reader", status: "published" }, { id: "a2", name: "Legal", status: "published" }] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<OrchestratorPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Try the step again" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/orchestrations/r1/retry", {}, "t"));

    fireEvent.change(screen.getByLabelText("Task"), { target: { value: "x" } });
    const add = await screen.findByLabelText("Add a step");
    fireEvent.change(add, { target: { value: "a1" } });
    fireEvent.change(add, { target: { value: "a1" } });
    fireEvent.change(screen.getByLabelText("Condition of step 2"), { target: { value: "refund" } });
    fireEvent.change(screen.getByLabelText("Retries of step 2"), { target: { value: "2" } });
    fireEvent.click(screen.getByLabelText("Step 2 may hand to Legal"));
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() =>
      expect(post).toHaveBeenLastCalledWith("/api/v1/orchestrations", { task: "x", budget_usd: 1, steps: [{ assistant_id: "a1", needs_approval: false }, { assistant_id: "a1", needs_approval: false, when: "refund", retries: 2, delegate_to: ["a2"] }] }, "t"),
    );
  });
});
