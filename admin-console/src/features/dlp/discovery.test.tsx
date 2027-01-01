import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as transport from "../../api/transport";
import { renderScreen, serve, teardown } from "../../test/screen";
import { DiscoveryPage } from "./DiscoveryPage";
import { RetrievalPage } from "./RetrievalPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

describe("data discovery and retrieval checks", () => {
  it("lists what each scanned file holds and uploads another", async () => {
    serve({ "/api/v1/dlp/discovery/files": [{ id: "f1", name: "staff.txt", source: "upload", sensitive_types: ["EMAIL_ADDRESS"], risk: "medium", scanned_at: "2026-12-30T09:00:00" }] });
    const upload = vi.spyOn(transport, "apiFetch").mockResolvedValue(new Response("{}", { status: 201 }));
    renderScreen(<DiscoveryPage />);
    expect(await screen.findByText("staff.txt")).not.toBeNull();
    expect(screen.getByText("EMAIL ADDRESS")).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Scan a file"), { target: { files: [new File(["x"], "plan.txt")] } });
    await waitFor(() => expect(upload).toHaveBeenCalledWith("/api/v1/dlp/discovery/files", expect.objectContaining({ method: "POST" })));
  });

  it("counts what the retrieval check kept out", async () => {
    serve({ "/api/v1/dlp/retrieval-checks": { days: 30, by_reason: { hidden_instruction: 2 }, recent: [{ chunk_id: "doc-7", reason: "hidden_instruction", created_at: "2026-12-30T09:00:00" }] } });
    renderScreen(<RetrievalPage />);
    expect(await screen.findByText("doc-7")).not.toBeNull();
    expect(screen.getAllByText("Hidden instruction").length).toBeGreaterThan(0);
  });
});
