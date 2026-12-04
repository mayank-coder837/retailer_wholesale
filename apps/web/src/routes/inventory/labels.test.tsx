import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const SUMMARY = {
  id: "p1",
  sku: "TH-40",
  name_en: "Cotton thread 40/2",
  name_ar: "خيط قطن",
  product_type: "stock",
  base_unit: "roll",
  category_id: null,
  brand_id: null,
  variant_count: 1,
  archived_at: null,
  sales_tax_code: null,
};

const VARIANT = { id: "v1", sku: "TH-40", values: [], custom_fields: {}, archived_at: null };

const WITH_BARCODE = {
  ...SUMMARY,
  variants: [VARIANT],
  barcodes: [{ id: "bc1", code: "4006381333931", kind: "ean13", unit: "roll", variant_id: "v1" }],
};

const WITHOUT_BARCODE = { ...SUMMARY, variants: [VARIANT], barcodes: [] };

function labelsApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /products": { status: 200, body: [SUMMARY] },
    "GET /products/p1": { status: 200, body: WITH_BARCODE },
    "POST /pricing/quote": {
      status: 200,
      body: {
        price: "10.0000",
        price_source: "price_list:Retail",
        source: "price_list",
        source_name: "Retail",
        converted: false,
        min_price: null,
        below_min: false,
        may_go_below_min: true,
        price_mode: "vat_exclusive",
      },
    },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

async function addThread() {
  await userEvent.type(await screen.findByLabelText("Find an item"), "thread");
  await userEvent.click(await screen.findByRole("button", { name: /Cotton thread 40\/2/ }));
}

describe("Barcode labels", () => {
  beforeAll(async () => {
    await initI18n();
    // The barcode library measures its caption on a canvas, which the test browser does not have.
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
      measureText: () => ({ width: 40 }),
    } as unknown as CanvasRenderingContext2D);
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/inventory/labels";
  });

  it("adds an item's barcode, counts the copies and prints one label for each", async () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => undefined);
    const { api } = labelsApi();
    render(<App api={api} />);

    await addThread();
    const list = await screen.findByRole("region", { name: "Labels to print" });
    expect(within(list).getByText("4006381333931")).toBeInTheDocument();

    const copies = screen.getByLabelText("Copies of the label for Cotton thread 40/2");
    await userEvent.clear(copies);
    await userEvent.type(copies, "3");
    const button = await screen.findByRole("button", { name: "Print 3 labels" });
    await userEvent.click(button);
    expect(print).toHaveBeenCalledTimes(1);

    // The paper has one label per copy; the preview shows one per item.
    const sheet = document.querySelector(".print-sheet--labels");
    expect(sheet?.querySelectorAll(".label-card")).toHaveLength(3);
    // A real EAN-13 is drawn: 95 modules, many bars.
    expect(sheet?.querySelectorAll("[aria-label='4006381333931'] rect").length).toBeGreaterThan(20);
    // 10.00 + 5% VAT, as a shopper sees it.
    await waitFor(() => expect(sheet).toHaveTextContent("AED 10.50"));
    print.mockRestore();
  });

  it("offers to create an in-store barcode for an item that has none", async () => {
    const { api, calls } = labelsApi({
      "GET /products/p1": { status: 200, body: WITHOUT_BARCODE },
      "POST /products/p1/barcodes": { status: 201, body: WITH_BARCODE },
    });
    render(<App api={api} />);

    await addThread();
    expect(await screen.findByText("Cotton thread 40/2 has no barcode yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Create an in-store barcode and add it" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/products/p1/barcodes")?.body).toEqual({
        variant_id: "v1",
        unit: "roll",
        code: null,
        kind: "ean13",
      }),
    );
    expect(await screen.findByRole("region", { name: "Labels to print" })).toHaveTextContent("4006381333931");
  });
});
