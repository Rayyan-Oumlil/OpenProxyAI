import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { CustomRules } from "./CustomRules";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const rule = { id: "r1", name: "Project names", kind: "words", config: { words: ["falcon"] }, applies_to: "prompts", action: "block", enabled: true, in_browser: false };

describe("browser check of a rule", () => {
  it("is turned on per rule", async () => {
    serve({ "/api/v1/dlp/rules": [rule, { ...rule, id: "r2", name: "Answers only", applies_to: "answers" }] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(
      <ConfirmProvider>
        <CustomRules />
      </ConfirmProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Check Project names in the browser" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/dlp/rules/r1", { in_browser: true }, "t"));
    expect(screen.queryByRole("button", { name: "Check Answers only in the browser" })).toBeNull();
  });
});
