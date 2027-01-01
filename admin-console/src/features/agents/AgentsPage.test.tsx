import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AgentsPage } from "./AgentsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const agent = (id: string, state: "healthy" | "paused") => ({
  id, name: id, owner: "ada@example.com", purpose: "Answer tickets", privileges: "Read", tool_servers: 2, actions_today: 40, state,
});

const answers = {
  "/api/v1/agents": { agents: [agent("support-bot", "healthy"), agent("old-bot", "paused")], actions_today: 40, waiting_approval: 1, loops_stopped: 0 },
  "/api/v1/approvals": [{ id: "p1", agent: "support-bot", tool: "github__deploy", preview: '{"env": "prod"}', expires_at: "2027-01-01T13:00:00" }],
  "/api/v1/api-keys": [{ id: "k1", name: "Support key", key_prefix: "opai_abc", is_active: true }],
};

describe("AgentsPage", () => {
  it("lists the agents and what is waiting for a person", async () => {
    serve(answers);
    renderScreen(<AgentsPage />);
    const table = await screen.findByRole("table", { name: "Agents" });
    expect(within(table).getByText("support-bot")).not.toBeNull();
    expect(within(table).getByText("Paused")).not.toBeNull();
    expect(await screen.findByText('{"env": "prod"}')).not.toBeNull();
  });

  it("pauses and resumes an agent", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AgentsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Pause support-bot" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/agents/support-bot/pause", undefined, "t"));
    fireEvent.click(screen.getByRole("button", { name: "Resume old-bot" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/agents/old-bot/resume", undefined, "t"));
  });

  it("approves a waiting call", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AgentsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve github__deploy" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/approvals/p1/decide", { approve: true }, "t"));
  });

  it("registers an agent on one of the keys", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<AgentsPage />);
    await screen.findByRole("option", { name: "Support key" });
    fireEvent.change(screen.getByLabelText("Agent name"), { target: { value: "invoice-bot" } });
    fireEvent.change(screen.getByLabelText("Its key"), { target: { value: "k1" } });
    fireEvent.change(screen.getByLabelText("Tools that need approval"), { target: { value: "github__deploy*, jira__delete" } });
    fireEvent.click(screen.getByRole("button", { name: "Register agent" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(
        "/api/v1/agents",
        { name: "invoice-bot", purpose: "", api_key_id: "k1", limits: { sign_off: ["github__deploy*", "jira__delete"] } },
        "t",
      ),
    );
  });
});
