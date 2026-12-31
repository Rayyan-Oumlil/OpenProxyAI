import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AlertRulesPage } from "./AlertRulesPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const rule = { id: "r1", name: "Provider errors", metric: "error_rate", comparison: "above", threshold: 0.1, window_minutes: 5, weekdays_only: false, filter: {}, enabled: true, state: "firing", firing_since: "2026-12-30T10:00:00" };

function show() {
  renderScreen(
    <ConfirmProvider>
      <AlertRulesPage />
    </ConfirmProvider>,
  );
}

describe("AlertRulesPage", () => {
  it("says what is firing and what each rule watches", async () => {
    serve({ "/api/v1/alert-rules": { headline: "1 alert is firing: Provider errors.", rules: [rule] } });
    show();
    expect(await screen.findByText("1 alert is firing: Provider errors.")).not.toBeNull();
    const row = screen.getByText("Provider errors").closest("tr")!;
    expect(within(row).getByText("Error rate above 10% over 5 minutes")).not.toBeNull();
    expect(within(row).getByText("Firing")).not.toBeNull();
  });

  it("creates a rule, turning a percentage into a share", async () => {
    serve({ "/api/v1/alert-rules": { headline: "No alert is firing.", rules: [] } });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    show();
    fireEvent.change(await screen.findByLabelText("Name"), { target: { value: "Errors" } });
    fireEvent.change(screen.getByLabelText("Threshold (%)"), { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith("/api/v1/alert-rules", { name: "Errors", metric: "error_rate", comparison: "above", threshold: 0.2, window_minutes: 5, weekdays_only: false }, "t"),
    );
  });

  it("turns a rule off and deletes it after confirming", async () => {
    serve({ "/api/v1/alert-rules": { headline: "", rules: [rule] } });
    const patch = vi.spyOn(apiClient, "patch").mockResolvedValue({});
    const del = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Turn off Provider errors" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith("/api/v1/alert-rules/r1", { enabled: false }, "t"));
    fireEvent.click(screen.getByRole("button", { name: "Delete Provider errors" }));
    fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete rule" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("/api/v1/alert-rules/r1", "t"));
  });
});
