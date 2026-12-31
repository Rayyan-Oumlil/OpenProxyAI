import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "./LoginPage";

const login = vi.hoisted(() => vi.fn());
vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ login, isAuthenticating: false, error: null }) }));

afterEach(cleanup);

const renderLogin = () =>
  render(
    <MemoryRouter>
      <LoginPage />
    </MemoryRouter>,
  );

describe("LoginPage", () => {
  it("signs in with what was typed", async () => {
    login.mockResolvedValue(undefined);
    renderLogin();
    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "ada@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "test-value" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(login).toHaveBeenCalledWith({ email: "ada@example.com", password: "test-value" }));
  });

  it("says how to sign in with a company account when asked", () => {
    renderLogin();
    expect(screen.getByRole("heading", { name: "How requests are decided" })).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sign in with your company account" }));
    expect(screen.getByRole("status").textContent).toContain("Use the sign-in link your company gave you");
  });
});
