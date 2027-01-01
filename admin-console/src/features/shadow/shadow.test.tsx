import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AccessRulesPage } from "./AccessRulesPage";
import { AiAppsPage } from "./AiAppsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const apps = { apps: [{ app: "chatgpt", name: "ChatGPT", people: 3, visits: 40, personal_accounts: 0, status: "not_reviewed" }], apps_found: 1, not_approved: 0, people_covered: 3, people_total: 10 };
const rules = { rules: [{ app: "*", action: "warn", note: "Use the assistant." }], services: [{ app: "chatgpt", name: "ChatGPT" }, { app: "claude", name: "Claude" }] };

describe("AiAppsPage", () => {
  it("says who is covered and records a decision about a service", async () => {
    serve({ "/api/v1/shadow/apps": apps });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<AiAppsPage />);
    expect(await screen.findByText("3 of 10")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Status of ChatGPT"), { target: { value: "not_approved" } });
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/shadow/apps/chatgpt", { status: "not_approved" }, "t"));
  });
});

describe("AccessRulesPage", () => {
  it("adds a rule above the catch-all, because the first match wins", async () => {
    serve({ "/api/v1/access-rules": rules });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<AccessRulesPage />);
    await screen.findByRole("option", { name: "Claude" });
    fireEvent.change(screen.getByLabelText("Service"), { target: { value: "claude" } });
    fireEvent.change(screen.getByLabelText("Action"), { target: { value: "allow" } });
    fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
    await waitFor(() =>
      expect(put).toHaveBeenCalledWith("/api/v1/access-rules", { rules: [{ app: "claude", action: "allow", note: "" }, ...rules.rules] }, "t"),
    );
  });
});
