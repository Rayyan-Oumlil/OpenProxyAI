import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { SavedQuestions } from "./SavedQuestions";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "t", user: { role: "admin" } }) }));

const URL = "/api/v1/analytics/saved-queries";
const spec = { view: "requests", select: [{ agg: "count" }] };

function show(current?: unknown, onRun = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SavedQuestions spec={current} onRun={onRun} />
    </QueryClientProvider>,
  );
  return onRun;
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("SavedQuestions", () => {
  it("lists what the gateway keeps, runs one again and deletes one", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue([{ id: "q1", name: "Daily count", spec, schedule: "daily", last_run_at: null }]);
    const remove = vi.spyOn(apiClient, "del").mockResolvedValue(undefined);
    const onRun = show();

    fireEvent.click(await screen.findByRole("button", { name: "Daily count" }));
    expect(onRun).toHaveBeenCalledWith(spec);
    expect(screen.getByText("Runs daily")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Delete Daily count" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(`${URL}/q1`, "t"));
  });

  it("saves the question that was just run", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue([]);
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({});
    show(spec);

    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "  Requests " } });
    fireEvent.change(screen.getByLabelText("Run it"), { target: { value: "weekly" } });
    fireEvent.click(screen.getByRole("button", { name: "Save question" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(URL, { name: "Requests", spec, schedule: "weekly" }, "t"));
  });
});
