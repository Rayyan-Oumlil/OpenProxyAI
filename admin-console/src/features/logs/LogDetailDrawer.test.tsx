import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LogDetailDrawer } from "./LogDetailDrawer";

const auth = vi.hoisted(() => ({ token: "tok", user: { role: "admin" } }));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => auth }));
vi.mock("../../api/client", () => ({ apiClient: { get: vi.fn() } }));

import { apiClient } from "../../api/client";

const get = vi.mocked(apiClient.get);
const detail = {
  id: "l1", request_id: "req-123", created_at: "2027-01-02T10:00:00Z", model: "anthropic/claude-sonnet-4-5", provider: "anthropic",
  status: "success", prompt_tokens: 10, completion_tokens: 5, total_tokens: 15, cost_usd: 0, latency_ms: 120, ttft_ms: null,
  error_message: null, policy_action: null, policy_reason: null, user_id: "u1", api_key_id: "k1", request_metadata: null,
  policy_triggered_rules: null,
};

function open() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <LogDetailDrawer logId="l1" onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  get.mockReset();
  get.mockResolvedValue(detail);
  auth.user.role = "admin";
});
afterEach(cleanup);

describe("LogDetailDrawer", () => {
  it("takes an admin to the saved prompt and answer", async () => {
    open();
    const link = await screen.findByRole("link", { name: "Prompt and answer" });
    expect(link.getAttribute("href")).toBe("/investigate?request=req-123");
  });

  it("does not offer it to anyone who may not read it", async () => {
    auth.user.role = "viewer";
    open();
    await screen.findByRole("link", { name: "Open full trace" });
    expect(screen.queryByRole("link", { name: "Prompt and answer" })).toBeNull();
  });
});
