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
});
