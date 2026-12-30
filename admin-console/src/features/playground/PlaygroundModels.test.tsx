import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PlaygroundPage } from "./PlaygroundPage";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "tok" }) }));
vi.mock("../../components/ui/ConfirmDialog", () => ({ useConfirm: () => vi.fn() }));
vi.mock("../../api/client", () => ({
  apiClient: { getPlaygroundModels: vi.fn(), compareModels: vi.fn(), getPromptTemplates: vi.fn() },
}));

import { apiClient } from "../../api/client";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <PlaygroundPage />
    </QueryClientProvider>,
  );
}

afterEach(cleanup);

describe("Playground models", () => {
  it("compares the models the gateway says the organization can call", async () => {
    vi.mocked(apiClient.getPlaygroundModels).mockResolvedValue({ models: ["openai/gpt-x", "anthropic/claude-y"] });
    vi.mocked(apiClient.compareModels).mockResolvedValue({ results: [] });
    renderPage();

    const picker = await screen.findByRole("combobox", { name: "Add a model" });
    fireEvent.change(picker, { target: { value: "openai/gpt-x" } });
    fireEvent.change(picker, { target: { value: "anthropic/claude-y" } });
    fireEvent.change(screen.getByPlaceholderText(/Enter your prompt/), { target: { value: "hi" } });
    fireEvent.click(screen.getByRole("button", { name: /Run/ }));

    await waitFor(() => expect(apiClient.compareModels).toHaveBeenCalled());
    expect(vi.mocked(apiClient.compareModels).mock.calls[0][0].models).toEqual(["openai/gpt-x", "anthropic/claude-y"]);
  });

  it("says what to do when no model is available", async () => {
    vi.mocked(apiClient.getPlaygroundModels).mockResolvedValue({ models: [] });
    renderPage();

    expect(await screen.findByText(/Add a provider key first/)).toBeTruthy();
  });
});
