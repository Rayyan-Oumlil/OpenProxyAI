import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { StaffChatPage } from "./StaffChatPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "member" } }) }));

afterEach(teardown);

const base = { "/api/v1/assistants/mine": [{ id: "a1", name: "HR help", memory: true }], "/api/v1/assistants/a1/memories": [{ id: "m1", text: "I work in Lyon." }], "/api/v1/assistant-actions": [] };
const ask = (text: string) => {
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
};

describe("staff chat", () => {
  it("keeps the conversation and says when a call waits", async () => {
    serve(base);
    const post = vi.spyOn(apiClient, "post").mockResolvedValueOnce({ answer: "25 days.", sources: ["leave.pdf"], tools_used: [], pending: null }).mockResolvedValueOnce({ answer: "This needs approval.", sources: [], tools_used: [], pending: { id: "x1", tool: "hr__book", arguments: {} } });
    renderScreen(<StaffChatPage />);
    await screen.findByLabelText("Message");

    ask("How much leave?");
    expect(await screen.findByText("25 days.")).not.toBeNull();
    ask("Book Friday");
    expect(await screen.findByText("This needs approval.")).not.toBeNull();

    expect(post).toHaveBeenLastCalledWith("/api/v1/assistants/a1/chat", { messages: [{ role: "user", content: "How much leave?" }, { role: "assistant", content: "25 days." }, { role: "user", content: "Book Friday" }] }, "t");
    expect(screen.getByText("Waiting for an administrator: hr__book")).not.toBeNull();
  });

  it("shows what is remembered and erases it", async () => {
    serve(base);
    const del = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    renderScreen(<StaffChatPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Forget: I work in Lyon." }));

    await waitFor(() => expect(del).toHaveBeenCalledWith("/api/v1/assistants/a1/memories/m1", "t"));
  });
});
