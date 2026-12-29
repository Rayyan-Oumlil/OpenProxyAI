import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AcceptInvitePage } from "./AcceptInvitePage";
import { LoginPage } from "./LoginPage";
import { SignupForm } from "./SignupPage";

const refused = () => Promise.reject(new Error("refused"));
const auth = vi.hoisted(() => ({
  login: vi.fn(),
  signup: vi.fn(),
  acceptInvite: vi.fn(),
  error: "Invalid credentials",
  isAuthenticating: false,
}));
vi.mock("../../state/AuthContext", () => ({ useAuth: () => auth }));

const unhandled = vi.fn();
beforeEach(() => {
  process.on("unhandledRejection", unhandled);
  unhandled.mockReset();
  auth.login.mockImplementation(refused);
  auth.signup.mockImplementation(refused);
  auth.acceptInvite.mockImplementation(refused);
});
afterEach(() => {
  process.off("unhandledRejection", unhandled);
  cleanup();
});

describe("a refused form says why, and throws nothing", () => {
  const cases: [string, ReactNode, () => ReturnType<typeof vi.fn>][] = [
    ["sign in", <LoginPage />, () => auth.login],
    ["sign up", <SignupForm />, () => auth.signup],
    ["invitation", <AcceptInvitePage />, () => auth.acceptInvite],
  ];

  it.each(cases)("%s", async (_name, page, called) => {
    const { container } = render(<MemoryRouter initialEntries={["/accept-invite?token=t"]}>{page}</MemoryRouter>);
    expect(screen.getByRole("alert").textContent).toBe("Invalid credentials");
    fireEvent.submit(container.querySelector("form")!);
    await waitFor(() => expect(called()).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(unhandled).not.toHaveBeenCalled();
  });
});
