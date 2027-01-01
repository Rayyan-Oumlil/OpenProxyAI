import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import * as transport from "../../api/transport";
import { renderScreen, serve, teardown } from "../../test/screen";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { CustomRules } from "./CustomRules";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("protected documents", () => {
  it("shows how many a rule holds and uploads another", async () => {
    serve({ "/api/v1/dlp/rules": [{ id: "d1", name: "Board papers", kind: "documents", config: { documents: ["merger.txt"], fingerprints: 40 }, applies_to: "prompts", action: "block", enabled: true }] });
    const upload = vi.spyOn(transport, "apiFetch").mockResolvedValue(new Response("{}"));
    renderScreen(
      <ConfirmProvider>
        <CustomRules />
      </ConfirmProvider>,
    );
    expect(await screen.findByText("1 protected document")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Add a document to Board papers"), { target: { files: [new File(["text"], "plan.txt")] } });
    await waitFor(() => expect(upload).toHaveBeenCalledWith("/api/v1/dlp/rules/d1/documents", expect.objectContaining({ method: "POST" })));
  });

  it("asks for reworded copies to be matched too", async () => {
    serve({ "/api/v1/dlp/rules": [{ id: "d1", name: "Board papers", kind: "documents", config: { documents: ["merger.txt"] }, applies_to: "prompts", action: "block", enabled: true }] });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    renderScreen(
      <ConfirmProvider>
        <CustomRules />
      </ConfirmProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Start matching reworded copies for Board papers" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/dlp/rules/d1", { config: { match_reworded: true } }, "t"));
  });
});
