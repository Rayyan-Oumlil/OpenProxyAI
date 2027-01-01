import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PolicyConfigRequest } from "../../api/types";
import { ResponseChecks } from "./ResponseChecks";

afterEach(cleanup);

describe("ResponseChecks", () => {
  it("turns a check on without touching the rest of the policy", () => {
    const form = { enforcement_mode: "enforce", response_checks: ["hidden_text"] } as PolicyConfigRequest;
    const setForm = vi.fn();
    render(<ResponseChecks form={form} setForm={setForm} isAdmin />);
    fireEvent.click(screen.getByLabelText("Remove links that send data out"));
    expect(setForm.mock.calls[0][0](form)).toEqual({ enforcement_mode: "enforce", response_checks: ["hidden_text", "links"] });
  });
});
