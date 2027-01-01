import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { GovernancePage } from "./GovernancePage";
import { PosturePage } from "./PosturePage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("PosturePage", () => {
  it("lists what is at risk, where to fix it, and why requests were stopped", async () => {
    serve({
      "/api/v1/posture": { findings: [{ check: "key_never_expires", severity: "medium", title: "This key never expires", fix: "/keys", asset_type: "api_key", asset_id: "k1", asset_name: "ci-bot" }] },
      "/api/v1/posture/analytics": { stopped_by_reason: [{ reason: "blocked_keyword", count: 3 }], stopped_per_day: Array(30).fill(0) },
    });
    renderScreen(<PosturePage />);
    expect(await screen.findByText("This key never expires")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Fix: ci-bot" }).getAttribute("href")).toBe("/keys");
    expect(await screen.findByText(/blocked_keyword/)).not.toBeNull();
  });
});

describe("GovernancePage", () => {
  it("sets the date an asset must be reviewed by", async () => {
    serve({ "/api/v1/governance/assets": [{ asset_type: "model", asset_id: "m1", name: "openai/gpt-4o", owner: null, review_by: null }] });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<GovernancePage />);
    fireEvent.change(await screen.findByLabelText("Review openai/gpt-4o by"), { target: { value: "2027-04-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Save the review date of openai/gpt-4o" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/governance/reviews", { asset_type: "model", asset_id: "m1", review_by: "2027-04-01" }, "t"));
  });
});
