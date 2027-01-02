import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "../../components/ui/ConfirmDialog";
import { ConnectorsPage } from "./ConnectorsPage";
import type { Connector } from "./types";

vi.mock("../../state/AuthContext", () => ({ useAuth: () => ({ token: "tok" }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("./api", () => ({
  connectorsApi: { list: vi.fn(), templates: vi.fn(), create: vi.fn(), update: vi.fn(), remove: vi.fn(), check: vi.fn(), addVersion: vi.fn(), activate: vi.fn() },
}));

import { connectorsApi } from "./api";

const api = vi.mocked(connectorsApi);
const PASSWORD = crypto.randomUUID();

const CONNECTOR: Connector = {
  id: "c1",
  name: "snow",
  kind: "openapi",
  base_url: "https://dev.example.com",
  auth_type: "bearer",
  has_secret: true,
  is_active: true,
  scan_mode: "log",
  template: "servicenow",
  health_path: null,
  health_status: "untested",
  health_detail: null,
  health_checked_at: null,
  current_version: 1,
  tables: [],
  tools: [
    { name: "list_incidents", description: "List incidents", write: false, enabled: true, target: "GET /table/incident" },
    { name: "create_incident", description: "Open an incident", write: true, enabled: false, target: "POST /table/incident" },
  ],
  skipped: [],
  versions: [{ version: 1, tool_count: 2, created_at: "2026-11-01T10:00:00Z" }],
  created_at: "2026-11-01T10:00:00Z",
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ConfirmProvider>
        <MemoryRouter>
          <ConnectorsPage />
        </MemoryRouter>
      </ConfirmProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  api.list.mockResolvedValue([CONNECTOR]);
  api.templates.mockResolvedValue([{ key: "servicenow", name: "ServiceNow Table API", address_hint: "https://x", tested_on_real_system: false }]);
  api.update.mockResolvedValue(CONNECTOR);
  api.check.mockResolvedValue(CONNECTOR);
  api.create.mockResolvedValue(CONNECTOR);
});
afterEach(cleanup);

describe("ConnectorsPage", () => {
  it("labels a template and an untested connection", async () => {
    renderPage();
    expect(await screen.findByText("Template, not tried on a real system")).toBeTruthy();
    expect(screen.getByText("Not tested")).toBeTruthy();
    expect(screen.queryByText("Checked OK")).toBeNull();
  });

  it("does not show a reachable system as working", async () => {
    api.list.mockResolvedValue([{ ...CONNECTOR, health_status: "reachable" }]);
    renderPage();
    expect(await screen.findByText("Reachable, not verified")).toBeTruthy();
  });

  it("checks the connection on request", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Check snow" }));
    await waitFor(() => expect(api.check).toHaveBeenCalledWith("c1", "tok"));
  });

  it("switches a write tool on only when asked", async () => {
    renderPage();
    fireEvent.click(await screen.findByText("snow"));
    const box = await screen.findByRole("checkbox", { name: "Allow create_incident" });
    expect((box as HTMLInputElement).checked).toBe(false);
    fireEvent.click(box);
    await waitFor(() => expect(api.update).toHaveBeenCalledWith("c1", { enabled_tools: ["list_incidents", "create_incident"] }, "tok"));
  });

  it("registers a read-only database with its allowed tables", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /Add connector/ }));
    fireEvent.change(screen.getByLabelText("Source"), { target: { value: "database" } });
    const fill = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    fill("Name", "warehouse");
    fill("Host", "db.example.com");
    fill("Database", "sales");
    fill("User", "reader");
    fill("Password", PASSWORD);
    fill("Allowed tables", "public.orders, public.customers");
    fireEvent.submit(screen.getByLabelText("Name").closest("form")!);
    await waitFor(() =>
      expect(api.create).toHaveBeenCalledWith(
        {
          name: "warehouse",
          kind: "database",
          database: { host: "db.example.com", port: 5432, database: "sales", user: "reader", password: PASSWORD, sslmode: "verify", tables: ["public.orders", "public.customers"] },
        },
        "tok",
      ),
    );
  });
});
