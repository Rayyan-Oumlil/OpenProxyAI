import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { ToolRulesPage } from "./ToolRulesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const rule = { id: "t1", name: "No refunds", tool_pattern: "payments__refund*", argument_pattern: "", action: "block", enabled: true, version: 1 };

describe("tool rules", () => {
  it("lists the rules, turns one off and adds another", async () => {
    serve({ "/api/v1/tool-rules": [rule] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<ToolRulesPage />);
    expect(await screen.findByText("No refunds")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Turn off No refunds" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/tool-rules/t1", { enabled: false }, "t"));

    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "No deletes" } });
    fireEvent.change(screen.getByLabelText("Tool"), { target: { value: "files__delete" } });
    fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/tool-rules", { name: "No deletes", tool_pattern: "files__delete", argument_pattern: "", action: "monitor" }, "t"));
  });
});
