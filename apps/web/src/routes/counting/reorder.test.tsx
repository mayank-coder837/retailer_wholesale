import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const LEVEL = {
  id: "lv1",
  business_id: "b1",
  variant_id: "v1",
  min_qty: "5.000000",
  max_qty: "20.000000",
  sku: "TH-40",
  name_en: "Cotton thread 40/2",
  name_ar: "خيط قطن",
  base_unit: "roll",
  on_hand: "3.000000",
};

const SUGGESTION = {
  variant_id: "v1",
  sku: "TH-40",
  name_en: "Cotton thread 40/2",
  name_ar: "خيط قطن",
  base_unit: "roll",
  on_hand: "3.000000",
  min_qty: "5.000000",
  max_qty: "20.000000",
  suggested_qty: "17.000000",
  sold_30d: "9.000000",
  unit_cost: "12.5000",
};

const SUPPLIER = { id: "s1", name_en: "Mill LLC", name_ar: "المصنع", is_supplier: true, is_customer: false };

function reorderApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /reorder/levels": { status: 200, body: [LEVEL] },
    "GET /reorder/suggestions": { status: 200, body: [SUGGESTION] },
    "GET /parties": { status: 200, body: [SUPPLIER] },
    "GET /businesses/b1/branches": {
      status: 200,
      body: [{ id: "br1", business_id: "b1", code: "HO", name_en: "Head office", name_ar: "الرئيسي" }],
    },
    "GET /branches/br1/warehouses": {
      status: 200,
      body: [
        { id: "w1", business_id: "b1", branch_id: "br1", code: "MAIN", name_en: "Main", name_ar: "الرئيسي" },
      ],
    },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Reorder", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/reorder";
  });

  it("turns what is low into a draft purchase order with the quantities as edited", async () => {
    const { api, calls } = reorderApi({
      "POST /reorder/draft-purchase-order": { status: 201, body: { document_id: "po1", lines: 1 } },
    });
    render(<App api={api} />);

    const qty = await screen.findByLabelText("Quantity to order of Cotton thread 40/2");
    expect(qty).toHaveValue("17");
    await userEvent.clear(qty);
    await userEvent.type(qty, "24");
    await screen.findByRole("option", { name: "Mill LLC" });
    await userEvent.click(screen.getByRole("button", { name: "Make a draft purchase order (1 item)" }));

    await waitFor(() => expect(calls.some((c) => c.path === "/reorder/draft-purchase-order")).toBe(true));
    expect(calls.find((c) => c.path === "/reorder/draft-purchase-order")!.body).toMatchObject({
      business_id: "b1",
      branch_id: "br1",
      warehouse_id: "w1",
      party_id: "s1",
      lines: [{ variant_id: "v1", qty: "24" }],
    });
    expect(await screen.findByRole("link", { name: "Open it" })).toBeInTheDocument();
  });

  it("leaves out an item that is unticked and refuses a bad quantity", async () => {
    const { api } = reorderApi();
    render(<App api={api} />);

    const make = await screen.findByRole("button", { name: /Make a draft purchase order/ });
    await screen.findByRole("option", { name: "Mill LLC" });
    await waitFor(() => expect(make).toBeEnabled());
    const qty = screen.getByLabelText("Quantity to order of Cotton thread 40/2");
    await userEvent.clear(qty);
    await userEvent.type(qty, "abc");
    expect(make).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Include Cotton thread 40/2 in the order"));
    expect(screen.getByRole("button", { name: /Make a draft purchase order \(0 items\)/ })).toBeDisabled();
  });

  it("lists the levels with stock on hand and sets a new one", async () => {
    const { api, calls } = reorderApi({
      "GET /products": {
        status: 200,
        body: [
          {
            id: "p2",
            sku: "ZP-1",
            name_en: "Zip 20cm",
            name_ar: "سحاب",
            product_type: "stock",
            base_unit: "pcs",
            category_id: null,
            brand_id: null,
            variant_count: 1,
            archived_at: null,
            sales_tax_code: null,
          },
        ],
      },
      "GET /products/p2": {
        status: 200,
        body: {
          id: "p2",
          sku: "ZP-1",
          name_en: "Zip 20cm",
          name_ar: "سحاب",
          product_type: "stock",
          base_unit: "pcs",
          variants: [{ id: "v2", sku: "ZP-1", values: [], custom_fields: {}, archived_at: null }],
          barcodes: [],
        },
      },
      "PUT /reorder/levels": { status: 200, body: { ...LEVEL, id: "lv2", variant_id: "v2" } },
    });
    render(<App api={api} />);

    const levels = await screen.findByRole("region", { name: "Reorder levels" });
    expect((await within(levels).findAllByText("Cotton thread 40/2")).length).toBeGreaterThan(0);
    await userEvent.type(within(levels).getByLabelText("Find an item"), "zip");
    await userEvent.click(await within(levels).findByRole("button", { name: /Zip 20cm/ }));
    await userEvent.type(within(levels).getByLabelText("Minimum"), "10");
    await userEvent.click(within(levels).getByRole("button", { name: "Save the level" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT" && c.path === "/reorder/levels")?.body).toEqual({
        business_id: "b1",
        variant_id: "v2",
        min_qty: "10",
        max_qty: null,
      }),
    );
  });
});
