import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const CONFLICT = {
  id: "c1",
  table_name: "customer_profile",
  row_id: "r1",
  field: "credit_days",
  kept_value: "30",
  lost_value: "45",
  kept_node_id: "n1",
  lost_node_id: "n2",
  kept_at: "2026-12-03T10:00:00Z",
  lost_at: "2026-12-03T09:00:00Z",
  reason: "later_edit",
  created_at: "2026-12-03T10:05:00Z",
  resolved_at: null,
  resolved_by: null,
};

describe("Sync conflicts", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/sync-conflicts";
  });

  it("shows what was kept and what was replaced, and puts the replaced value back", async () => {
    const { api, calls } = shopApi({
      signedIn: true,
      "GET /sync/conflicts": { status: 200, body: [CONFLICT] },
      "POST /sync/conflicts/c1/restore": {
        status: 200,
        body: { ...CONFLICT, resolved_at: "2026-12-04T08:00:00Z" },
      },
    } as Parameters<typeof shopApi>[0]);
    render(<App api={api} />);

    expect(await screen.findByText("credit days of a customer profile")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
    expect(screen.getByText("45")).toBeInTheDocument();
    expect(screen.getByText("The later edit won.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Put the replaced value back" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/sync/conflicts/c1/restore")).toBe(true));
  });

  it("says so when everything agrees", async () => {
    const { api } = shopApi({
      signedIn: true,
      "GET /sync/conflicts": { status: 200, body: [] },
    } as Parameters<typeof shopApi>[0]);
    render(<App api={api} />);
    expect(await screen.findByText("No conflicts. Everything agrees.")).toBeInTheDocument();
  });
});
