import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { InvestigatePage } from "./InvestigatePage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const found = {
  request_id: "r-1", messages: [{ role: "user", content: "reset a password" }], answer: "Call the desk.",
  steps: [{ stage: "Request", found: "2026-12-30 09:00" }], scores: [], causes: ["It was scored 0 on helpful."],
};

describe("investigate", () => {
  it("shows what happened to a request and saves it as a test case", async () => {
    serve({ "/api/v1/investigate/r-1": found, "/api/v1/datasets": [{ id: "d1", name: "Regressions" }] });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<InvestigatePage />);
    fireEvent.change(screen.getByLabelText("Request id"), { target: { value: " r-1 " } });
    fireEvent.click(screen.getByRole("button", { name: "Look" }));
    expect(await screen.findByText("It was scored 0 on helpful.")).not.toBeNull();
    expect(screen.getByText("Call the desk.")).not.toBeNull();
    fireEvent.change(await screen.findByLabelText("Dataset"), { target: { value: "d1" } });
    fireEvent.click(screen.getByRole("button", { name: "Save as test case" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/datasets/d1/items", { messages: found.messages }, "t"));
    expect(await screen.findByText("Saved as a test case.")).not.toBeNull();
  });
});
