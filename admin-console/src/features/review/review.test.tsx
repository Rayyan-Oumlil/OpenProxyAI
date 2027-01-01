import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { KnowledgePage } from "./KnowledgePage";
import { ReviewQueuePage } from "./ReviewQueuePage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const answers = {
  "/api/v1/review-queue": [
    { request_id: "r1", reason: "Graded well", score: 1, question: "How do I reset it?", answer: "Hold the button." },
    { request_id: "r2", reason: "Marked down", score: 0, question: "Can I get a refund?", answer: "No." },
  ],
  "/api/v1/evaluators": [
    { id: "e1", name: "helpful", type: "llm_judge" },
    { id: "e2", name: "same", type: "exact" },
  ],
  "/api/v1/scoring-policies": [{ id: "p1", evaluator_id: "e1", sample_rate: 0.1, model: null, enabled: true, scored: 12, failed: 1 }],
};

describe("ReviewQueuePage", () => {
  it("approves only what is ticked", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ decided: 1 });
    renderScreen(<ReviewQueuePage />);
    const button = await screen.findByRole("button", { name: "Approve selected" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(await screen.findByRole("checkbox", { name: "Select: How do I reset it?" }));
    fireEvent.click(button);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/review-queue/decide", { request_ids: ["r1"], approve: true }, "t"));
  });

  it("shows how automatic scoring is doing, and pauses it", async () => {
    serve(answers);
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(<ReviewQueuePage />);
    expect(await screen.findByText(/10% of requests · 12 graded · 1 could not be graded/)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Pause helpful" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/scoring-policies/p1", { enabled: false }, "t"));
  });

  it("starts grading with an evaluator that can grade live traffic", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<ReviewQueuePage />);
    await screen.findByRole("option", { name: "helpful" });
    expect(screen.queryByRole("option", { name: "same" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Evaluator"), { target: { value: "e1" } });
    fireEvent.change(screen.getByLabelText("Share of requests (%)"), { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Start grading" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/scoring-policies", { evaluator_id: "e1", sample_rate: 0.25 }, "t"));
  });
});

describe("KnowledgePage", () => {
  it("lists what was approved and by whom, and removes it", async () => {
    serve({ "/api/v1/knowledge": [{ id: "k1", question: "Refunds?", answer: "Within 30 days.", approved_by: "ada@example.com", approved_at: "2027-01-01T10:00:00" }] });
    const remove = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    renderScreen(<KnowledgePage />);
    expect(await screen.findByText("ada@example.com", { exact: false })).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Remove: Refunds?" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith("/api/v1/knowledge/k1", "t"));
  });
});
