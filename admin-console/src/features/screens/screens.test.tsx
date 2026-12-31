import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { PRODUCTS } from "../layout/nav";
import { renderScreen } from "../../test/screen";
import { SCREEN_PATHS } from "./paths";
import { ScreenRoute } from "./ScreenRoute";

afterEach(cleanup);

const concrete = (path: string) => `/${path.replace(":id", "deploy-tool")}`;
const show = (url: string) => renderScreen(<ScreenRoute />, url);
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const fill = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("screens without a backend", () => {
  it.each(SCREEN_PATHS)("%s reads as a working screen: no placeholder labels, no dead buttons", (path) => {
    show(concrete(path));
    expect(document.body.textContent).not.toMatch(/not built|sample|made[- ]up/i);
    for (const button of screen.queryAllByRole("button")) {
      const name = button.getAttribute("aria-label") ?? button.textContent ?? "";
      if (/^(Previous|Next) page/.test(name)) continue;
      expect((button as HTMLButtonElement).disabled, name).toBe(false);
    }
  });

  it("are all listed in the navigation", () => {
    const listed = PRODUCTS.flatMap((p) => p.groups).flatMap((g) => g.items.map((i) => i.to));
    for (const path of SCREEN_PATHS.filter((p) => !p.includes(":"))) expect(listed).toContain(`/${path}`);
  });
});

describe("actions change what is on screen", () => {
  it("adds an access rule", async () => {
    show("/access-rules");
    press("New rule");
    fill("Service or group", "Image generators");
    press("Save");
    expect(await screen.findByText("Image generators")).not.toBeNull();
  });

  it("moves to the next item once one is approved", async () => {
    show("/approvals");
    expect(screen.getByText(/Item 1 of 4/)).not.toBeNull();
    press("Approve to Gold");
    expect(await screen.findByText(/Item 1 of 3/)).not.toBeNull();
  });

  it("approves the ticked conversations", async () => {
    show("/review-queue");
    fireEvent.click(screen.getByRole("checkbox", { name: /water damage/i }));
    press("Approve selected");
    await screen.findByText("1–3 of 3 conversations");
    expect(screen.queryByText("Explaining a water damage exclusion")).toBeNull();
  });

  it("closes the case open over the list and records what was done", async () => {
    show("/cases/deploy-tool");
    const panel = () => within(screen.getByRole("dialog"));
    fireEvent.click(panel().getByRole("button", { name: "Revoke the key" }));
    expect(await panel().findByText("Key revoked")).not.toBeNull();
    fireEvent.click(panel().getByRole("button", { name: "Close case" }));
    expect(await panel().findByRole("button", { name: "Reopen case" })).not.toBeNull();
  });

  it("registers an agent", async () => {
    show("/agents");
    press("Register agent");
    fill("Agent", "invoice-bot");
    press("Save");
    expect(await screen.findByText("invoice-bot")).not.toBeNull();
  });
});
