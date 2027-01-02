import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as transport from "../../api/transport";
import { renderScreen, serve, teardown } from "../../test/screen";
import { DependencyMapPage } from "./DependencyMapPage";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

afterEach(teardown);

const map = {
  nodes: [
    { id: "agent:1", type: "agent", name: "claims-triage", details: {} },
    { id: "model:m", type: "model", name: "openai/gpt-6-luna", details: { registered: "no" } },
    { id: "provider:openai", type: "provider", name: "openai", details: {} },
  ],
  edges: [
    { source: "agent:1", target: "model:m", seen: "observed" },
    { source: "model:m", target: "provider:openai", seen: "configured" },
  ],
};

describe("DependencyMapPage", () => {
  it("says for each part what it depends on and what depends on it", async () => {
    serve({ "/api/v1/dependency-map": map });
    renderScreen(<DependencyMapPage />);
    const models = await screen.findByRole("region", { name: "Models" });
    expect(within(models).getByText("Not in the model registry")).not.toBeNull();
    expect(within(models).getByText("Uses: openai")).not.toBeNull();
    expect(within(models).getByText("Used by: claims-triage")).not.toBeNull();
  });

  it("downloads the bill of materials", async () => {
    serve({ "/api/v1/dependency-map": map });
    const get = vi.spyOn(transport, "apiFetch").mockResolvedValue(new Response("{}"));
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderScreen(<DependencyMapPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Download AI BOM" }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    expect(get).toHaveBeenCalledWith("/api/v1/dependency-map/bom", { headers: { Authorization: "Bearer t" } });
  });
});
