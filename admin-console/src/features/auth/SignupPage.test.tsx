import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { SignupPage } from "./SignupPage";

vi.mock("../../api/client", () => ({ apiClient: { get: vi.fn() } }));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ signup: vi.fn(), isAuthenticating: false, error: null }) }));

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SignupPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(cleanup);

describe("SignupPage", () => {
  it("says sign-up is closed and offers the demo instead of a form that refuses everyone", async () => {
    vi.mocked(apiClient.get).mockResolvedValue({ open: false });
    show();
    await screen.findByRole("heading", { name: "Sign-up is closed" });
    expect(screen.queryByLabelText("Password")).toBeNull();
    expect(screen.getByRole("link", { name: "Try the demo" }).getAttribute("href")).toBe("/demo");
    fireEvent.click(screen.getByRole("button", { name: "My address was approved" }));
    screen.getByLabelText("Password");
  });

  it.each([["an open gateway", () => Promise.resolve({ open: true })], ["a gateway without this address", () => Promise.reject(new Error("Not Found"))]])("shows the form on %s", async (_, answer) => {
    vi.mocked(apiClient.get).mockImplementation(answer);
    show();
    await screen.findByLabelText("Password");
  });
});
