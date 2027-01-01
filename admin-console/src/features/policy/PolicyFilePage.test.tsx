import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { Identities } from "../agents/Identities";
import { PolicyFilePage } from "./PolicyFilePage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const answers = {
  "/api/v1/attribute-rules": { rules: [{ id: "no-bots", effect: "block", models: ["openai/*"] }] },
  "/api/v1/teams": [],
  "/api/v1/policy-file/versions": { versions: [], current_matches_latest: false },
  "/api/v1/policy-file": { document: "version: 1\n" },
};

describe("PolicyFilePage", () => {
  it("adds a rule beside the ones already there", async () => {
    serve(answers);
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<PolicyFilePage />);
    expect(await screen.findByText("model openai/*")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Rule name"), { target: { value: "watch" } });
    fireEvent.change(screen.getByLabelText("Models"), { target: { value: "x/*" } });
    fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/attribute-rules",
      { rules: [{ id: "no-bots", effect: "block", models: ["openai/*"] }, { id: "watch", effect: "log", models: ["x/*"] }] }, "t"));
  });

  it("applies the file only after its changes were shown", async () => {
    serve(answers);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ changes: [{ field: "enforcement_mode", from: "off", to: "enforce" }] });
    renderScreen(<PolicyFilePage />);
    await screen.findByDisplayValue(/version: 1/);
    const apply = screen.getByRole("button", { name: "Apply" }) as HTMLButtonElement;
    expect(apply.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Check changes" }));
    expect(await screen.findByText("enforcement_mode")).not.toBeNull();
    fireEvent.click(apply);
    await waitFor(() => expect(post).toHaveBeenLastCalledWith("/api/v1/policy-file/apply", { document: "version: 1\n", note: "" }, "t"));
  });
});

describe("Identities", () => {
  it("shows a new credential once and holds an agent to short-lived ones", async () => {
    serve({ "/api/v1/agents/a1/credentials": [] });
    vi.spyOn(apiClient, "post").mockResolvedValue({ token: "opai_agt_demo" });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(<Identities agents={[{ id: "a1", name: "bot", owner: "", purpose: "", privileges: "", tool_servers: 0, actions_today: 0, state: "healthy", limits: { sign_off: [] } }]} />);
    fireEvent.change(screen.getByLabelText("Agent identity"), { target: { value: "a1" } });
    fireEvent.click(screen.getByRole("button", { name: "Issue credential" }));
    expect(await screen.findByText("opai_agt_demo")).not.toBeNull();
    fireEvent.click(screen.getByLabelText("Its key only issues short-lived credentials"));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/agents/a1", { limits: { sign_off: [], short_lived_only: true } }, "t"));
  });
});
