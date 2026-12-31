import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SearchTable } from "./SearchTable";

afterEach(cleanup);

const rows = Array.from({ length: 12 }, (_, i) => ({ id: `r${i}`, name: i === 11 ? "zebra" : `item ${i}` }));

function renderTable() {
  return render(
    <SearchTable
      caption="Items"
      noun="items"
      rows={rows}
      getRowId={(r) => r.id}
      columns={[{ key: "name", header: "Name", cell: (r) => r.name }]}
      searchText={(r) => r.name}
      empty={{ title: "Nothing here", detail: "" }}
      pageSize={5}
    />,
  );
}

describe("SearchTable", () => {
  it("pages through the rows and says which ones are shown", () => {
    renderTable();
    expect(screen.getByText("1–5 of 12 items")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByText("6–10 of 12 items")).toBeTruthy();
    expect(screen.getByText("item 5")).toBeTruthy();
  });

  it("searches every row, not only the page on screen, and returns to the first page", () => {
    renderTable();
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    fireEvent.change(screen.getByRole("searchbox", { name: "Search items" }), { target: { value: "ZEB" } });
    expect(screen.getByText("zebra")).toBeTruthy();
    expect(screen.getByText("1–1 of 1 items")).toBeTruthy();
  });

  it("says nothing matches, and keeps the search box to clear it", () => {
    renderTable();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "nope" } });
    expect(screen.getByText("Nothing matches your search")).toBeTruthy();
    expect(screen.getByRole("searchbox")).toBeTruthy();
  });
});
