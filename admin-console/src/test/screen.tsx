import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";

import { apiClient } from "../api/client";

/** Answers GETs by the longest matching path prefix; anything not listed fails like a broken endpoint. */
export function serve(answers: Record<string, unknown>) {
  return vi.spyOn(apiClient, "get").mockImplementation(async (path: string) => {
    const hit = Object.keys(answers)
      .sort((a, b) => b.length - a.length)
      .find((prefix) => path.startsWith(prefix));
    if (!hit) throw new Error("boom");
    return answers[hit] as never;
  });
}

export function renderScreen(element: ReactNode, url = "/", path = "*") {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path={path} element={element} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

export function teardown() {
  cleanup();
  vi.restoreAllMocks();
  window.localStorage.clear();
}
