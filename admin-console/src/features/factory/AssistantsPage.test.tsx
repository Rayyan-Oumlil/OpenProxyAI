import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AssistantsPage } from "./AssistantsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const helper = { id: "a1", name: "Claims helper", instructions: "Answer in French.", model: "openai/gpt-4o-mini", team_ids: [], status: "published", version: 2, live_instructions: "Answer about claims.", documents: ["payouts.txt"] };

describe("assistants", () => {
  it("publishes the draft and asks the assistant a question", async () => {
    serve({ "/api/v1/assistants": [helper], "/api/v1/assistants/a1/versions": [], "/api/v1/teams": [], "/api/v1/playground/models": { models: ["openai/gpt-4o-mini"] } });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ answer: "Within ten days.", sources: ["payouts.txt"] });
    renderScreen(<AssistantsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open Claims helper" }));
    expect(screen.getByText("The draft differs from what people talk to.")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Publish the draft" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/assistants/a1/publish", { note: "" }, "t"));

    fireEvent.change(screen.getByLabelText("Question"), { target: { value: "When?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText("Within ten days.")).not.toBeNull();
    expect(screen.getByText("Sources: payouts.txt")).not.toBeNull();
  });
});
