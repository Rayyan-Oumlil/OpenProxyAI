import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AssistantsPage } from "./AssistantsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const helper = { id: "a1", name: "Claims helper", instructions: "Answer in French.", model: "openai/gpt-4o-mini", team_ids: [], status: "published", version: 2, live_instructions: "Answer about claims.", documents: ["payouts.txt"], source_ids: [], document_access: {}, meaning_search: true, waiting: 0 };

describe("assistants", () => {
  it("publishes the draft and asks the assistant a question", async () => {
    serve({ "/api/v1/assistants": [helper], "/api/v1/assistants/a1/versions": [], "/api/v1/assistants/a1/checks": [], "/api/v1/assistants/tools": [], "/api/v1/assistants/templates": [], "/api/v1/assistant-actions": [], "/api/v1/teams": [], "/api/v1/playground/models": { models: ["openai/gpt-4o-mini"] } });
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

  it("saves only what can be changed, with the sources it answers from", async () => {
    serve({ "/api/v1/assistants": [helper], "/api/v1/assistants/a1/versions": [], "/api/v1/assistants/a1/checks": [], "/api/v1/assistants/tools": [], "/api/v1/assistants/templates": [], "/api/v1/assistant-actions": [], "/api/v1/teams": [], "/api/v1/playground/models": { models: [] }, "/api/v1/sources": [{ id: "s1", name: "HR policies" }] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(<AssistantsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open Claims helper" }));
    const [box] = await screen.findAllByLabelText("HR policies");
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "Save the draft" }));
    await waitFor(() =>
      expect(patch).toHaveBeenCalledWith("/api/v1/assistants/a1", { name: "Claims helper", instructions: "Answer in French.", model: "openai/gpt-4o-mini", team_ids: [], source_ids: ["s1"], tools: [], memory: false }, "t"),
    );
  });

  it("limits a document to a team", async () => {
    serve({ "/api/v1/assistants": [helper], "/api/v1/assistants/a1/versions": [], "/api/v1/assistants/a1/checks": [], "/api/v1/assistants/tools": [], "/api/v1/assistants/templates": [], "/api/v1/assistant-actions": [], "/api/v1/teams": [{ id: "t1", name: "Claims" }], "/api/v1/playground/models": { models: [] } });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<AssistantsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open Claims helper" }));
    expect(screen.getByText("Everyone who can use the assistant")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Change who can read payouts.txt" }));
    const group = await screen.findByRole("group", { name: "Teams that can be quoted payouts.txt (none ticked: everyone)" });
    fireEvent.click(await within(group).findByLabelText("Claims"));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/assistants/a1/documents/access", { document: "payouts.txt", team_ids: ["t1"] }, "t"));
  });
});
