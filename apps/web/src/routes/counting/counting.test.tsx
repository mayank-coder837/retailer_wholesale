import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const BRANCH = { id: "br1", business_id: "b1", code: "HO", name_en: "Head office", name_ar: "الرئيسي" };
const WAREHOUSE = {
  id: "w1",
  business_id: "b1",
  branch_id: "br1",
  code: "MAIN",
  name_en: "Main warehouse",
  name_ar: "المستودع الرئيسي",
};

const line = (over: Record<string, unknown> = {}) => ({
  id: "l1",
  variant_id: "v1",
  sku: "TH-40",
  name_en: "Cotton thread 40/2",
  name_ar: "خيط قطن",
  base_unit: "roll",
  batch_id: null,
  batch_no: null,
  system_qty: "20.000000",
  counted_qty: null,
  variance: null,
  ...over,
});

const count = (over: Record<string, unknown> = {}) => ({
  id: "c1",
  business_id: "b1",
  branch_id: "br1",
  warehouse_id: "w1",
  count_date: "2026-12-02",
  status: "open",
  note: null,
  adjustment_document_id: null,
  lines: [
    line(),
    line({ id: "l2", variant_id: "v2", sku: "RB-25", name_en: "Gift ribbon", system_qty: "14.000000" }),
  ],
  ...over,
});

const base = {
  signedIn: true,
  "GET /businesses/b1/branches": { status: 200, body: [BRANCH] },
  "GET /branches/br1/warehouses": { status: 200, body: [WAREHOUSE] },
} as const;

describe("Stock counts", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
  });

  it("lists counts and starts one for a warehouse, then opens its sheet", async () => {
    window.location.hash = "#/stock-counts";
    const { api, calls } = shopApi({
      ...base,
      "GET /stock-counts": { status: 200, body: [count({ id: "c0", status: "finished" })] },
      "POST /stock-counts": { status: 201, body: count() },
      "GET /stock-counts/c1": { status: 200, body: count() },
    });
    render(<App api={api} />);

    expect(await screen.findByRole("link", { name: /Count of 2026-12-02/ })).toBeInTheDocument();
    await screen.findByRole("option", { name: "Main warehouse" });
    await userEvent.click(screen.getByRole("button", { name: "Start a count" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.path === "/stock-counts")?.body).toMatchObject({
        business_id: "b1",
        branch_id: "br1",
        warehouse_id: "w1",
        variant_ids: [],
      }),
    );
    expect(await screen.findByText("Cotton thread 40/2")).toBeInTheDocument();
    expect(window.location.hash).toBe("#/stock-counts/c1");
  });

  it("saves counted quantities, shows the difference and finishes into an adjustment", async () => {
    window.location.hash = "#/stock-counts/c1";
    let current = count();
    const { api, calls } = shopApi({
      ...base,
      "GET /stock-counts/c1": () => ({ status: 200, body: current }),
      "PUT /stock-counts/c1/counted": () => {
        current = count({ lines: [line({ counted_qty: "18", variance: "-2.000000" }), current.lines[1]] });
        return { status: 200, body: current };
      },
      "POST /stock-counts/c1/finish": () => {
        current = count({ status: "finished", adjustment_document_id: "adj1" });
        return { status: 200, body: current };
      },
    });
    render(<App api={api} />);

    const input = await screen.findByLabelText("Counted quantity of Cotton thread 40/2");
    await userEvent.type(input, "18");
    // Finishing waits until what was typed is saved.
    expect(screen.getByRole("button", { name: "Finish and make the adjustment" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Save counts" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/stock-counts/c1/counted")?.body).toEqual({
        lines: [{ line_id: "l1", counted_qty: "18" }],
        found: [],
      }),
    );
    const row = (await screen.findByText("-2")).closest("tr")!;
    expect(within(row).getByText("Cotton thread 40/2")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Items nobody counted"), "zero");
    await userEvent.click(screen.getByRole("button", { name: "Finish and make the adjustment" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/stock-counts/c1/finish")?.body).toEqual({ uncounted: "zero" }),
    );
    const link = await screen.findByRole("link", { name: "Open the adjustment" });
    expect(link.getAttribute("href")).toMatch(/\/inventory\/documents\/adj1$/);
  });

  it("shows a count that is already finished without boxes to type in", async () => {
    window.location.hash = "#/stock-counts/c1";
    const { api } = shopApi({
      ...base,
      "GET /stock-counts/c1": {
        status: 200,
        body: count({ status: "finished", lines: [line({ counted_qty: "20", variance: "0.000000" })] }),
      },
    });
    render(<App api={api} />);

    expect(await screen.findByText("Finished")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: "Save counts" })).toBeNull();
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    window.location.hash = "#/stock-counts";
    const { api } = shopApi({ ...base, "GET /stock-counts": { status: 200, body: [] } });
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "جرد المخزون" })).toBeInTheDocument();
    expect(await screen.findByText("لا عمليات جرد بعد.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "بدء جرد" })).toBeInTheDocument();
  });
});
