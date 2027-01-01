import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { renderScreen, serve, teardown } from "../../test/screen";
import { FrameworksPage } from "./FrameworksPage";
import { RisksPage } from "./RisksPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("RisksPage", () => {
  it("shows a risk with what it is about, and adds one", async () => {
    serve({
      "/api/v1/governance/risks": [{ id: "r1", title: "Wrong advice", level: "high", score: 16, status: "open", mitigation: "", owner: "nina@x.example", review_by: null, links: [{ kind: "asset", ref: "model:m1", label: null }] }],
      "/api/v1/governance/risks/link-options": [{ kind: "finding", ref: "injection_detection_off", label: "Prompt injection detection is off" }],
    });
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    renderScreen(<RisksPage />);
    expect(await screen.findByText(/asset no longer present/)).not.toBeNull();
    await screen.findByRole("option", { name: "finding: Prompt injection detection is off" });
    fireEvent.change(screen.getByLabelText("Risk"), { target: { value: "Leak" } });
    fireEvent.change(screen.getByLabelText("About"), { target: { value: "finding|injection_detection_off" } });
    fireEvent.click(screen.getByRole("button", { name: "Add risk" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/v1/governance/risks",
      { title: "Leak", mitigation: "", likelihood: 3, impact: 3, links: [{ kind: "finding", ref: "injection_detection_off" }] }, "t"));
  });
});

describe("FrameworksPage", () => {
  it("shows each control's status, its evidence and what stays with the customer", async () => {
    serve({
      "/api/v1/governance/frameworks": [{ key: "osfi_e23", name: "OSFI E-23", note: "Not a certification.", sources: ["https://example.com"], checked: "2027-01-01",
        controls: [{ id: "2.1", title: "Models are tracked", status: "partly", evidence: ["1 of 2 models."], your_part: "Add the others." }] }],
    });
    renderScreen(<FrameworksPage />);
    expect(await screen.findByText("Partly")).not.toBeNull();
    expect(screen.getByText("1 of 2 models.")).not.toBeNull();
    expect(screen.getByText("Yours to do: Add the others.")).not.toBeNull();
    expect(screen.getByRole("button", { name: "Download evidence pack" })).not.toBeNull();
  });
});
