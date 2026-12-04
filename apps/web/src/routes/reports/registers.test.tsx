import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const REGISTER = {
  business_id: "b1",
  date_from: "2026-12-01",
  date_to: "2026-12-04",
  count: 2,
  net: "80.0000",
  vat: "4.0000",
  total: "84.0000",
  rows: [
    {
      document_id: "d1",
      doc_type: "sales_invoice",
      number: "INV-2026-00001",
      doc_date: "2026-12-02",
      party_id: "p1",
      party_name_en: "Ali Traders",
      party_name_ar: "علي",
      net: "100.0000",
      vat: "5.0000",
      total: "105.0000",
    },
    {
      document_id: "d2",
      doc_type: "sales_return",
      number: "SR-2026-00001",
      doc_date: "2026-12-03",
      party_id: "p1",
      party_name_en: "Ali Traders",
      party_name_ar: "علي",
      net: "-20.0000",
      vat: "-1.0000",
      total: "-21.0000",
    },
  ],
};

const SUMMARY = {
  business_id: "b1",
  date_from: "2026-12-01",
  date_to: "2026-12-04",
  by: "party",
  net: "400.0000",
  vat: "20.0000",
  total: "420.0000",
  rows: [
    {
      key: "p2",
      name_en: "Bin Saeed",
      name_ar: "بن سعيد",
      sku: null,
      documents: 1,
      qty_base: null,
      net: "300.0000",
      vat: "15.0000",
      total: "315.0000",
    },
    {
      key: "p1",
      name_en: "Ali Traders",
      name_ar: "علي",
      sku: null,
      documents: 1,
      qty_base: null,
      net: "100.0000",
      vat: "5.0000",
      total: "105.0000",
    },
  ],
};

const OPEN_ORDERS = {
  business_id: "b1",
  orders: [
    {
      document_id: "po1",
      number: "PO-2026-00001",
      doc_date: "2026-11-20",
      party_id: "s1",
      party_name_en: "Gulf Mills",
      party_name_ar: "مصانع الخليج",
      status: "partly_received",
      ordered_qty: "30.000000",
      open_qty: "18.000000",
      total: "300.0000",
    },
  ],
};

function reportApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /reports/sales-register": { status: 200, body: REGISTER },
    "GET /reports/sales-summary": { status: 200, body: SUMMARY },
    "GET /reports/open-purchase-orders": { status: 200, body: OPEN_ORDERS },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Registers and summaries", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
  });

  it("shows the sales register with returns as negatives and the totals", async () => {
    window.location.hash = "#/reports/sales-register";
    const { api } = reportApi();
    render(<App api={api} />);

    const table = await screen.findByRole("table", { name: "Sales register" });
    expect(within(table).getByText("INV-2026-00001")).toBeInTheDocument();
    expect(within(table).getByText("-21.00")).toBeInTheDocument();
    expect(within(table).getByText("return")).toBeInTheDocument();
    expect(within(table).getByTestId("register-vat")).toHaveTextContent("4.00");
    expect(within(table).getByTestId("register-total")).toHaveTextContent("84.00");
  });

  it("downloads the register as Excel for the period shown", async () => {
    window.location.hash = "#/reports/sales-register";
    const { api, calls } = reportApi({
      "GET /exports/sales-register": { status: 200, body: "x" },
    });
    render(<App api={api} />);

    await screen.findByRole("table", { name: "Sales register" });
    await userEvent.click(screen.getByRole("button", { name: "Excel" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/exports/sales-register")).toBe(true));
    const call = calls.find((c) => c.path === "/exports/sales-register")!;
    expect(call.query).toContain("format=xlsx");
    expect(call.query).toContain("from=2026-12-01");
    expect(call.query).toContain("to=2026-12-04");
  });

  it("prints through the print dialog", async () => {
    window.location.hash = "#/reports/sales-register";
    const print = vi.spyOn(window, "print").mockImplementation(() => undefined);
    const { api } = reportApi();
    render(<App api={api} />);
    await screen.findByRole("table", { name: "Sales register" });
    await userEvent.click(screen.getByRole("button", { name: "Print or save as PDF" }));
    expect(print).toHaveBeenCalledTimes(1);
    print.mockRestore();
  });

  it("groups sales by customer, and by item on request", async () => {
    window.location.hash = "#/reports/sales-summary";
    const byItem = {
      ...SUMMARY,
      by: "item",
      rows: [
        {
          key: "v1",
          name_en: "Fabric",
          name_ar: "قماش",
          sku: "FAB",
          documents: 2,
          qty_base: "40.000000",
          net: "400.0000",
          vat: "20.0000",
          total: "420.0000",
        },
      ],
    };
    const { api, calls } = reportApi({
      "GET /reports/sales-summary": (): { status: number; body: unknown } =>
        calls.at(-1)?.query.includes("by=item")
          ? { status: 200, body: byItem }
          : { status: 200, body: SUMMARY },
    });
    render(<App api={api} />);

    const table = await screen.findByRole("table", { name: "Sales summary" });
    const names = within(table)
      .getAllByRole("rowheader")
      .map((r) => r.textContent);
    expect(names).toEqual(["Bin Saeed", "Ali Traders", "Total"]);
    expect(within(table).getByTestId("summary-net")).toHaveTextContent("400.00");

    await userEvent.click(screen.getByRole("button", { name: "Item" }));
    expect(await screen.findByText("FAB")).toBeInTheDocument();
    expect(screen.getByText("40")).toBeInTheDocument();
  });

  it("lists the purchase orders still to receive", async () => {
    window.location.hash = "#/reports/open-purchase-orders";
    const { api } = reportApi();
    render(<App api={api} />);

    const table = await screen.findByRole("table", { name: "Orders still to receive" });
    expect(within(table).getByText("PO-2026-00001")).toBeInTheDocument();
    expect(within(table).getByText("Gulf Mills")).toBeInTheDocument();
    expect(within(table).getByText("Partly received")).toBeInTheDocument();
    expect(within(table).getByText("18")).toBeInTheDocument();
  });
});
