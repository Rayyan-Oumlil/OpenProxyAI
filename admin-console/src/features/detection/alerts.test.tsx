import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { AlertsPage } from "./AlertsPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("AlertsPage", () => {
  it("names a new network and saves how closely to watch", async () => {
    serve({
      "/api/v1/detections": {
        open: 1, high: 0, median_close_minutes: null, settings: { sensitivity: "medium", weekly_report: false },
        detections: [{ id: "a1", kind: "new_network", severity: "medium", subject_name: "batch key", evidence: { network: "198.51.100.0/24" }, created_at: "2027-01-01T10:00:00" }],
      },
    });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({});
    renderScreen(<AlertsPage />);
    expect(await screen.findByText("Used from a new network, 198.51.100.0/24")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Sensitivity"), { target: { value: "high" } });
    await waitFor(() => expect(put).toHaveBeenCalledWith("/api/v1/detections/settings", { sensitivity: "high", weekly_report: false }, "t"));
  });
});
