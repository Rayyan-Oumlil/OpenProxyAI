import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AlertsPage } from "./AlertsPage";
import { CasesPage } from "./CasesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const alert = { id: "d1", kind: "repeated_blocks", severity: "high", subject_type: "api_key", subject_id: "k1", subject_name: "ci-bot", evidence: { count: 7, minutes: 10 }, case_id: null, created_at: "2027-01-01T10:00:00" };
const found = { detections: [alert], open: 1, high: 1, median_close_minutes: null, per_day: Array(30).fill(0) };
const kase = { id: "c1", title: "Too many blocks", severity: "high", state: "investigating", owner_id: "u1", opened_at: "2027-01-01T10:05:00", closed_at: null, alerts: 1 };
const detail = {
  ...kase,
  detections: [alert],
  events: [{ at: "2027-01-01T10:05:00", actor: "ada@example.com", text: "Case opened" }],
  timeline: [{ at: "2027-01-01T09:59:00", what: "request", outcome: "stopped", detail: "blocked_keyword", request_id: "r1" }],
};

describe("AlertsPage", () => {
  it("says what happened and opens a case about it", async () => {
    serve({ "/api/v1/detections": found });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue(kase);
    renderScreen(<AlertsPage />);
    expect(await screen.findByText("7 requests stopped in 10 minutes")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open a case for ci-bot" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/api/v1/cases", { title: "7 requests stopped in 10 minutes: ci-bot", severity: "high", detection_ids: ["d1"] }, "t"),
    );
  });
});

describe("CasesPage", () => {
  const answers = { "/api/v1/cases": [kase], "/api/v1/cases/c1": detail };
  const open = () => renderScreen(<CasesPage />, "/cases/c1", "/cases/:id");

  it("shows what happened around the alert", async () => {
    serve(answers);
    open();
    expect(await screen.findByText(/blocked_keyword/)).not.toBeNull();
    expect(screen.getByText(/Case opened/)).not.toBeNull();
  });

  it("exports the sealed copy the server makes", async () => {
    serve({ ...answers, "/api/v1/cases/c1/export": { records: [], signature: "x" } });
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Export" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(apiClient.get).toHaveBeenCalledWith("/api/v1/cases/c1/export", "t");
  });

  it("revokes the key of the case, and closes it", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Revoke the key ci-bot" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/cases/c1/respond", { action: "revoke_key", subject_id: "k1" }, "t"));
    fireEvent.click(screen.getByRole("button", { name: "Close case" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/cases/c1", { state: "closed" }, "t"));
  });
});
