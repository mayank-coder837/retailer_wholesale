import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { UNREACHABLE } from "@/test/fake-api";
import { shopApi } from "@/test/shop-api";

const account = (id: string, code: string, name: string, type: string) => ({
  id,
  business_id: "b1",
  code,
  name_en: name,
  name_ar: name,
  parent_id: null,
  account_type: type,
  nature: "asset",
  is_group: false,
  is_system: false,
  archived_at: null,
});

const REGISTER = {
  id: "reg1",
  business_id: "b1",
  branch_id: "br1",
  warehouse_id: "w1",
  code: "T1",
  name: "Till 1",
  cash_account_id: "cash1",
  card_account_id: "bank1",
  walk_in_party_id: null,
  archived_at: null,
};

const SHIFT = {
  id: "sh1",
  register_id: "reg1",
  business_id: "b1",
  opened_by: "u1",
  opened_at: "2026-12-02T05:00:00Z",
  opening_float: "100.0000",
  status: "open",
  closed_at: null,
  closed_by: null,
  expected_cash: null,
  counted_cash: null,
  difference: null,
};

const summary = (over: Record<string, unknown> = {}) => ({
  shift: SHIFT,
  sales: 3,
  total: "260.0000",
  cash: "160.0000",
  card: "100.0000",
  on_account: "0.0000",
  change_given: "15.0000",
  returns: 0,
  refunded_cash: "0.0000",
  refunded_card: "0.0000",
  expected_cash: "260.0000",
  ...over,
});

const PRODUCT = {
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
  variants: [{ id: "v1", sku: "TH-40", values: [], custom_fields: {}, archived_at: null }],
};

const QUOTE = {
  price: "10.0000",
  price_source: "price_list:Retail",
  source: "price_list",
  source_name: "Retail",
  converted: false,
  min_price: null,
  below_min: false,
  may_go_below_min: true,
  price_mode: "vat_exclusive",
};

function tillApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /pos/registers": { status: 200, body: [REGISTER] },
    "GET /pos/registers/reg1/shift": { status: 200, body: summary() },
    "GET /products": { status: 200, body: [PRODUCT] },
    "GET /products/p1": { status: 200, body: PRODUCT },
    "POST /pricing/quote": { status: 200, body: QUOTE },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

async function addThread() {
  await userEvent.type(await screen.findByLabelText("Find an item"), "thread");
  await userEvent.click(await screen.findByRole("button", { name: /Cotton thread 40\/2/ }));
  await screen.findByTestId("cart-TH-40");
}

describe("The till", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/till";
  });

  it("sets up the first till from a warehouse and a cash account", async () => {
    const { api, calls } = tillApi({
      "GET /pos/registers": { status: 200, body: [] },
      "GET /businesses/b1/branches": {
        status: 200,
        body: [{ id: "br1", business_id: "b1", code: "HO", name_en: "Head office", name_ar: "الرئيسي" }],
      },
      "GET /branches/br1/warehouses": {
        status: 200,
        body: [
          {
            id: "w1",
            business_id: "b1",
            branch_id: "br1",
            code: "MAIN",
            name_en: "Main",
            name_ar: "الرئيسي",
          },
        ],
      },
      "GET /accounts": {
        status: 200,
        body: [account("cash1", "1100", "Cash", "cash"), account("bank1", "1150", "Bank", "bank")],
      },
      "POST /pos/registers": { status: 201, body: REGISTER },
    });
    render(<App api={api} />);

    await screen.findByRole("option", { name: "1100 · Cash" });
    await userEvent.selectOptions(screen.getByLabelText("Card payments go to"), "bank1");
    await userEvent.click(screen.getByRole("button", { name: "Create the till" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.path === "/pos/registers")?.body).toEqual({
        business_id: "b1",
        branch_id: "br1",
        warehouse_id: "w1",
        code: "T1",
        name: "Till 1",
        cash_account_id: "cash1",
        card_account_id: "bank1",
      }),
    );
  });

  it("opens a shift with the cash already in the drawer", async () => {
    const { api, calls } = tillApi({
      "GET /pos/registers/reg1/shift": { status: 200, body: null },
      "POST /pos/shifts": { status: 201, body: SHIFT },
    });
    render(<App api={api} />);

    await userEvent.type(await screen.findByLabelText("Opening float (AED)"), "100");
    await userEvent.click(screen.getByRole("button", { name: "Open the shift" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.path === "/pos/shifts")?.body).toEqual({
        register_id: "reg1",
        opening_float: "100",
      }),
    );
  });

  it("shows the running X report for the open shift", async () => {
    const { api } = tillApi();
    render(<App api={api} />);

    expect(await screen.findByTestId("x-sales")).toHaveTextContent("3");
    expect(screen.getByTestId("x-total")).toHaveTextContent("260.00");
    expect(screen.getByTestId("x-expectedCash")).toHaveTextContent("260.00");
  });

  it("rings up a sale: price from the engine, VAT per line, change, one retry key", async () => {
    const sale = {
      id: "s1",
      invoice_id: "i1",
      invoice_number: "INV-2026-00500",
      total: "21.0000",
      tax_total: "1.0000",
      cash_applied: "21.0000",
      card_applied: "0.0000",
      on_account: "0.0000",
      change_given: "9.0000",
      receipts: [],
      warnings: [],
    };
    const { api, calls } = tillApi({ "POST /pos/sales": { status: 201, body: sale } });
    render(<App api={api} />);

    await addThread();
    const qty = screen.getByLabelText("Quantity of Cotton thread 40/2");
    await userEvent.clear(qty);
    await userEvent.type(qty, "2");

    // 2 x 10.00 = 20.00 + 5% VAT 1.00 = 21.00
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("21.00"));
    await userEvent.type(screen.getByLabelText("Cash handed over (AED)"), "30");
    expect(screen.getByRole("status")).toHaveTextContent("Change: AED 9.00");

    await userEvent.click(screen.getByRole("button", { name: "Complete the sale" }));

    await waitFor(() => expect(calls.some((c) => c.path === "/pos/sales")).toBe(true));
    const posted = calls.find((c) => c.path === "/pos/sales")!;
    expect(posted.body).toEqual({
      shift_id: "sh1",
      price_mode: "vat_exclusive",
      lines: [{ variant_id: "v1", unit: "roll", qty: "2", unit_price: "10" }],
      tenders: [{ method: "cash", amount: "30.00" }],
    });
    expect(posted.idempotencyKey).toMatch(/.{8,}/);
    expect(await screen.findByTestId("change-due")).toHaveTextContent("Give change: AED 9.00");
    expect(screen.getAllByText("INV-2026-00500").length).toBeGreaterThan(0);
  });

  it("a scanned carton barcode adds the carton, not the base unit", async () => {
    const { api, calls } = tillApi({
      "GET /barcodes/2123456789012": {
        status: 200,
        body: {
          code: "2123456789012",
          kind: "internal",
          product_id: "p1",
          product_sku: "TH-40",
          product_name_en: "Cotton thread 40/2",
          product_name_ar: "خيط قطن",
          variant_id: "v1",
          variant_sku: "TH-40",
          values: [],
          unit: "carton",
          factor_to_base: "12.000000",
          base_unit: "roll",
        },
      },
    });
    render(<App api={api} />);

    await userEvent.type(await screen.findByLabelText("Find an item"), "2123456789012{Enter}");
    const row = await screen.findByTestId("cart-TH-40");
    expect(row).toHaveTextContent("carton");
    await waitFor(() =>
      expect(calls.find((c) => c.path === "/pricing/quote")?.body).toMatchObject({ unit: "carton" }),
    );
  });

  it("sells to a named customer and leaves the unpaid part on account", async () => {
    const sale = {
      id: "s2",
      invoice_id: "i2",
      invoice_number: "INV-2026-00501",
      total: "10.5000",
      tax_total: "0.5000",
      cash_applied: "5.0000",
      card_applied: "0.0000",
      on_account: "5.5000",
      change_given: "0.0000",
      receipts: [],
      warnings: [],
    };
    const { api, calls } = tillApi({
      "GET /parties": {
        status: 200,
        body: [{ id: "c1", name_en: "Gulf Tailors", name_ar: "خياطو الخليج" }],
      },
      "POST /pos/sales": { status: 201, body: sale },
    });
    render(<App api={api} />);

    await addThread();
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("10.50"));
    await userEvent.type(screen.getByLabelText("Cash handed over (AED)"), "5");
    expect(screen.getByRole("button", { name: "Complete the sale" })).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Sell to a customer (optional)"), "gulf");
    await userEvent.click(await screen.findByRole("button", { name: "Gulf Tailors" }));
    expect(screen.getByRole("status")).toHaveTextContent("On account: AED 5.50");
    await userEvent.click(screen.getByRole("button", { name: "Complete the sale" }));

    await waitFor(() => expect(calls.some((c) => c.path === "/pos/sales")).toBe(true));
    expect(calls.find((c) => c.path === "/pos/sales")!.body).toMatchObject({
      party_id: "c1",
      tenders: [{ method: "cash", amount: "5.00" }],
    });
    expect(await screen.findByTestId("receipt-on-account")).toHaveTextContent("5.50");
  });

  it("prints the receipt slip with the items, VAT and change", async () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => undefined);
    const sale = {
      id: "s3",
      invoice_id: "i3",
      invoice_number: "INV-2026-00502",
      total: "10.5000",
      tax_total: "0.5000",
      cash_applied: "10.5000",
      card_applied: "0.0000",
      on_account: "0.0000",
      change_given: "4.5000",
      receipts: [],
      warnings: [],
    };
    const { api } = tillApi({ "POST /pos/sales": { status: 201, body: sale } });
    render(<App api={api} />);

    await addThread();
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("10.50"));
    await userEvent.type(screen.getByLabelText("Cash handed over (AED)"), "15");
    await userEvent.click(screen.getByRole("button", { name: "Complete the sale" }));
    await userEvent.click(await screen.findByRole("button", { name: "Print receipt" }));

    expect(print).toHaveBeenCalledTimes(1);
    const slip = screen.getByLabelText("Receipt", { selector: ".print-sheet" });
    expect(slip).toHaveTextContent("INV-2026-00502");
    expect(slip).toHaveTextContent("Cotton thread 40/2");
    expect(slip).toHaveTextContent("1 roll × 10.00");
    expect(slip).toHaveTextContent("Change4.50");
    print.mockRestore();
  });

  it("holds a sale for the next customer and recalls it later", async () => {
    localStorage.clear();
    const { api } = tillApi();
    render(<App api={api} />);

    await addThread();
    await userEvent.click(screen.getByRole("button", { name: "Hold this sale" }));
    expect(screen.queryByTestId("cart-TH-40")).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: /Held sales/ })).toHaveTextContent("1 item");

    await userEvent.click(screen.getByRole("button", { name: "Recall" }));
    expect(await screen.findByTestId("cart-TH-40")).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: /Held sales/ })).not.toBeInTheDocument();
  });

  it("takes a till sale back: finds it, sends the quantities, shows the refund", async () => {
    const found = {
      invoice_id: "i9",
      invoice_number: "INV-2026-00700",
      total: "31.5000",
      party_id: "w1",
      lines: [
        {
          line_id: "ln1",
          variant_id: "v1",
          sku: "TH-40",
          name_en: "Cotton thread 40/2",
          name_ar: "خيط قطن",
          unit: "roll",
          factor_to_base: "1.000000",
          qty_open_base: "3.000000",
          qty_open: "3.000000",
          unit_price: "10.0000",
          price_mode: "vat_exclusive",
        },
      ],
    };
    const back = {
      id: "r1",
      return_id: "d1",
      return_number: "SR-2026-00001",
      total: "10.5000",
      refund_cash: "10.5000",
      refund_card: "0.0000",
      on_account_reduced: "0.0000",
      voucher: null,
    };
    const { api, calls } = tillApi({
      "GET /pos/sales/lookup": { status: 200, body: found },
      "POST /pos/returns": { status: 201, body: back },
    });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Take a sale back" }));
    await userEvent.type(screen.getByLabelText("Invoice number"), "INV-2026-00700");
    await userEvent.click(screen.getByRole("button", { name: "Find the sale" }));
    const qty = await screen.findByLabelText("Quantity coming back of Cotton thread 40/2");
    const refund = screen.getByRole("button", { name: "Take back and refund" });
    expect(refund).toBeDisabled();
    await userEvent.type(qty, "4"); // more than the 3 that can come back
    expect(refund).toBeDisabled();
    await userEvent.clear(qty);
    await userEvent.type(qty, "1");
    await userEvent.click(refund);

    await waitFor(() => expect(calls.some((c) => c.path === "/pos/returns")).toBe(true));
    expect(calls.find((c) => c.path === "/pos/returns")!.body).toEqual({
      shift_id: "sh1",
      invoice_id: "i9",
      method: "cash",
      lines: [{ line_id: "ln1", qty: "1" }],
    });
    expect(await screen.findByTestId("refund-due")).toHaveTextContent("Give back in cash: AED 10.50");
  });

  it("keeps a sale on this PC when the branch PC cannot be reached, then sends it with the same key", async () => {
    localStorage.clear();
    const sale = {
      id: "s4",
      invoice_id: "i4",
      invoice_number: "INV-2026-00503",
      total: "10.5000",
      tax_total: "0.5000",
      cash_applied: "10.5000",
      card_applied: "0.0000",
      on_account: "0.0000",
      change_given: "0.0000",
      receipts: [],
      warnings: [],
    };
    let attempts = 0;
    const { api, calls } = tillApi({
      "POST /pos/sales": () => (attempts++ === 0 ? UNREACHABLE : { status: 201, body: sale }),
    });
    render(<App api={api} />);

    await addThread();
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("10.50"));
    await userEvent.type(screen.getByLabelText("Cash handed over (AED)"), "10.50");
    await userEvent.click(screen.getByRole("button", { name: "Complete the sale" }));

    expect(await screen.findByRole("heading", { name: "Saved on this PC" })).toBeInTheDocument();
    const banner = await screen.findByRole("region", { name: "Sales waiting to be sent" });
    expect(banner).toHaveTextContent("1 sale is saved on this PC");
    // The shift cannot be closed while a sale is waiting.
    expect(screen.getByRole("button", { name: "Close the shift" })).toBeDisabled();

    await userEvent.click(within(banner).getByRole("button", { name: "Send now" }));
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Sales waiting to be sent" })).toBeNull(),
    );
    const sent = calls.filter((c) => c.path === "/pos/sales");
    expect(sent).toHaveLength(2);
    expect(sent[1]!.idempotencyKey).toBe(sent[0]!.idempotencyKey);
    expect(sent[1]!.body).toEqual(sent[0]!.body);
  });

  it("will not complete a sale until it is paid in full, and refuses too much on card", async () => {
    const { api } = tillApi();
    render(<App api={api} />);

    await addThread();
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("10.50"));
    const complete = screen.getByRole("button", { name: "Complete the sale" });
    expect(complete).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Cash handed over (AED)"), "5");
    expect(screen.getByRole("status")).toHaveTextContent("Still to pay: AED 5.50");
    expect(complete).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Card (AED)"), "20");
    expect(screen.getByText("The card amount cannot be more than the total.")).toBeInTheDocument();
    expect(complete).toBeDisabled();
  });

  it("uses a typed price when the engine has none", async () => {
    const { api } = tillApi({
      "POST /pricing/quote": { status: 200, body: { ...QUOTE, price: null } },
    });
    render(<App api={api} />);

    await addThread();
    expect(screen.getByTestId("till-total")).toHaveTextContent("—");
    await userEvent.type(screen.getByLabelText("Price of Cotton thread 40/2"), "8");

    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("8.40"));
  });

  it("shows the server's reason when a sale is refused", async () => {
    const { api } = tillApi({
      "POST /pos/sales": { status: 422, body: { code: "pos_underpaid" } },
    });
    render(<App api={api} />);

    await addThread();
    await waitFor(() => expect(screen.getByTestId("till-total")).toHaveTextContent("10.50"));
    await userEvent.click(screen.getByRole("button", { name: "Exact" }));
    await userEvent.click(screen.getByRole("button", { name: "Complete the sale" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("The payment does not cover the total.");
  });

  it("closes the shift with a count and says how far the drawer is off", async () => {
    const closed = {
      ...summary(),
      shift: { ...SHIFT, status: "closed", counted_cash: "255.0000", difference: "-5.0000" },
    };
    const { api, calls } = tillApi({ "POST /pos/shifts/sh1/close": { status: 200, body: closed } });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Close the shift" }));
    await userEvent.type(screen.getByLabelText("Counted (AED)"), "255");
    await userEvent.click(screen.getByRole("button", { name: "Close and save" }));

    expect(await screen.findByText("The drawer is short by AED 5.00.")).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/pos/shifts/sh1/close")?.body).toEqual({ counted_cash: "255" });
  });

  it("keeps the closing result on screen once the till has no open shift", async () => {
    let isOpen = true;
    const closed = {
      ...summary(),
      shift: { ...SHIFT, status: "closed", counted_cash: "255.0000", difference: "-5.0000" },
    };
    const { api } = tillApi({
      "GET /pos/registers/reg1/shift": () => ({ status: 200, body: isOpen ? summary() : null }),
      "POST /pos/shifts/sh1/close": () => {
        isOpen = false;
        return { status: 200, body: closed };
      },
    });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Close the shift" }));
    await userEvent.type(screen.getByLabelText("Counted (AED)"), "255");
    await userEvent.click(screen.getByRole("button", { name: "Close and save" }));

    // The shift is gone, so a new one can be opened, and the result of the last one is still shown.
    expect(await screen.findByRole("button", { name: "Open the shift" })).toBeInTheDocument();
    expect(screen.getByText("The drawer is short by AED 5.00.")).toBeInTheDocument();
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    const { api } = tillApi();
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "الصندوق" })).toBeInTheDocument();
    expect(await screen.findByLabelText("ابحث عن صنف")).toBeInTheDocument();
    expect(
      within(screen.getByRole("main")).getByRole("button", { name: "إغلاق الوردية" }),
    ).toBeInTheDocument();
  });
});
