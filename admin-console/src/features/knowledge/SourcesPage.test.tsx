import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../../test/screen";
import { SourcesPage } from "./SourcesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const source = {
  id: "s1", name: "HR policies", kind: "folder", config: { path: "hr" }, team_ids: [], status: "ok", error: null, synced_at: "2026-12-31T10:00:00",
  documents: { indexed: 2, duplicate: 1, held: 1, failed: 0, low: 2, medium: 1, high: 1 }, sensitive: { EMAIL_ADDRESS: 1 },
};
const held = { id: "d1", name: "plan.txt", status: "held", reason: "A data protection rule blocks it.", risk: "high", sensitive_types: ["Code names"], team_ids: null };

const screenWith = () => {
  serve({ "/api/v1/sources": [source], "/api/v1/sources/s1/documents": [held], "/api/v1/teams": [{ id: "t1", name: "HR" }] });
  renderScreen(
    <ConfirmProvider>
      <SourcesPage />
    </ConfirmProvider>,
  );
};

describe("knowledge sources", () => {
  it("shows what was found and reads the source again", async () => {
    screenWith();
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    fireEvent.click(await screen.findByRole("button", { name: "Open HR policies" }));
    expect(await screen.findByText("Held back")).not.toBeNull();
    expect(screen.getByText(/A data protection rule blocks it/)).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Check everything again" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/sources/s1/sync", { full: true }, "t"));
  });

  it("adds a web source", async () => {
    screenWith();
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    fireEvent.change(await screen.findByLabelText("Name"), { target: { value: "Handbook" } });
    fireEvent.change(screen.getByLabelText("Read from"), { target: { value: "web" } });
    fireEvent.change(screen.getByLabelText("Addresses, one per line"), { target: { value: "https://example.com/a\nhttps://example.com/b" } });
    fireEvent.click(screen.getByRole("button", { name: "Add source" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(
        "/api/v1/sources",
        { name: "Handbook", kind: "web", config: { urls: ["https://example.com/a", "https://example.com/b"], follow_links: false }, secret: {}, team_ids: [] },
        "t",
      ),
    );
  });
});
