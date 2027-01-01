import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { TopicsPanel } from "./TopicsPanel";
import { UserContextPage } from "./UserContextPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("question topics and user context", () => {
  it("shows each topic's share and starts labelling", async () => {
    serve({ "/api/v1/intelligence/insights": { topics: [{ topic: "Claims", count: 3, share: 0.75 }], configured: ["Claims"], labelled: 4, unlabelled: 2 }, "/api/v1/playground/models": { models: ["openai/gpt-4o-mini"] } });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ queued: 2 });
    renderScreen(<TopicsPanel />);
    expect(await screen.findByText("75%")).not.toBeNull();
    fireEvent.change(await screen.findByLabelText("Model that labels"), { target: { value: "openai/gpt-4o-mini" } });
    fireEvent.click(screen.getByRole("button", { name: "Label 2 new questions" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/intelligence/label", { model: "openai/gpt-4o-mini" }, "t"));
  });

  it("saves what a person asks to have added about themself", async () => {
    serve({ "/api/v1/me/context": { enabled: false, style: "", tasks: "", language: "" } });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<UserContextPage />);
    fireEvent.change(await screen.findByLabelText("Writing style"), { target: { value: "Short" } });
    fireEvent.click(screen.getByLabelText("Add this to my assistant chats"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/me/context", { enabled: true, style: "Short", tasks: "", language: "" }, "t"));
  });
});
