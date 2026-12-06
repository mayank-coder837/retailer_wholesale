import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const CUSTOMER = {
  id: "c1",
  name_en: "Kothari Trading",
  name_ar: "كوثاري",
  is_customer: true,
  is_supplier: false,
};
const SUPPLIER = {
  id: "s1",
  name_en: "Gulf Mills",
  name_ar: "مصانع الخليج",
  is_customer: false,
  is_supplier: true,
};

const row = (over: Record<string, unknown>) => ({
  kind: "bill",
  day: "2026-02-25",
  invoice: "INV-1001",
  paid_for: null,
  doc_type: "journal",
  narration: null,
  bill: "58300.0000",
  paid: null,
  balance: "58300.0000",
  due: "2026-03-27",
  days: null,
  ...over,
});

const STATEMENT = {
  party_id: "c1",
  name_en: "Kothari Trading",
  name_ar: "كوثاري",
  side: "customer",
  view: "statement",
  currency: "AED",
  as_of: "2026-12-06",
  columns: ["date", "invoice", "paid_for", "bill", "paid", "balance"],
  total_balance: "2955.0000",
  rows: [
    row({}),
    row({
      kind: "payment",
      day: "2026-05-11",
      invoice: "RV-2026-00001",
      paid_for: "INV-1001",
      doc_type: "receipt",
      narration: "paid by cheque",
      bill: null,
      paid: "11546.2000",
      balance: "46753.8000",
      due: null,
    }),
  ],
};

function sheetApi(handler?: (query: string) => { status: number; body: unknown }) {
  const holder: { calls: { path: string; query: string }[] } = { calls: [] };
  const made = shopApi({
    signedIn: true,
    "GET /parties": () => ({ status: 200, body: [CUSTOMER, SUPPLIER] }),
    "GET /parties/c1/statement-sheet": () =>
      handler ? handler(holder.calls.at(-1)?.query ?? "") : { status: 200, body: STATEMENT },
    "GET /parties/c1/statement-sheet/file": { status: 200, body: "x" },
  } as Parameters<typeof shopApi>[0]);
  holder.calls = made.calls;
  return made;
}

describe("Statement sheet", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/statement-sheet";
  });

  it("asks for a party first, then draws the sheet with the total band and header", async () => {
    const { api } = sheetApi();
    render(<App api={api} />);

    expect(await screen.findByText("Choose a customer or supplier to see the sheet.")).toBeInTheDocument();
    const select = await screen.findByLabelText("Customer");
    await within(select).findByRole("option", { name: "Kothari Trading" });
    await userEvent.selectOptions(select, "c1");

    const table = await screen.findByRole("table", { name: "Statement sheet" });
    expect(within(table).getByTestId("sheet-total")).toHaveTextContent("2,955.00");
    expect(within(table).getByText("Total Balance")).toBeInTheDocument();
    expect(within(table).getByText("25-02-2026")).toBeInTheDocument();
    expect(within(table).getByText("11,546.20")).toBeInTheDocument();
    // What the payment was for.
    expect(within(table).getAllByText("INV-1001")).toHaveLength(2);
    expect(within(table).getByRole("columnheader", { name: "Paid for" })).toBeInTheDocument();
    expect(within(table).queryByRole("columnheader", { name: "Due date" })).toBeNull();
  });

  it("asks for exactly the chosen columns and shows them", async () => {
    const withDue = { ...STATEMENT, columns: ["date", "invoice", "bill", "due"] };
    const { api, calls } = sheetApi((query) =>
      query.includes("columns=date%2Cinvoice%2Cbill%2Cdue") || query.includes("columns=date,invoice,bill,due")
        ? { status: 200, body: withDue }
        : { status: 200, body: STATEMENT },
    );
    render(<App api={api} />);

    await within(await screen.findByLabelText("Customer")).findByRole("option", { name: "Kothari Trading" });
    await userEvent.selectOptions(screen.getByLabelText("Customer"), "c1");
    await screen.findByRole("table", { name: "Statement sheet" });

    const columns = screen.getByRole("group", { name: "Columns" });
    await userEvent.click(within(columns).getByLabelText("Paid for"));
    await userEvent.click(within(columns).getByLabelText("Paid"));
    await userEvent.click(within(columns).getByLabelText("Balance"));
    await userEvent.click(within(columns).getByLabelText("Due date"));

    await waitFor(() => {
      const last = calls.filter((c) => c.path === "/parties/c1/statement-sheet").at(-1)!;
      expect(decodeURIComponent(last.query)).toContain("columns=date,invoice,bill,due");
    });
    const table = await screen.findByRole("table", { name: "Statement sheet" });
    expect(await within(table).findByRole("columnheader", { name: "Due date" })).toBeInTheDocument();
    expect(within(table).queryByRole("columnheader", { name: "Paid for" })).toBeNull();
  });

  it("shows only what is pending when asked, and calls the money pending", async () => {
    const pending = {
      ...STATEMENT,
      view: "pending",
      total_balance: "2955.0000",
      rows: [
        row({ invoice: "INV-1003", bill: "52994.0000", paid: "52439.0000", balance: "555.0000", days: 12 }),
      ],
    };
    const { api, calls } = sheetApi((query) =>
      query.includes("view=pending") ? { status: 200, body: pending } : { status: 200, body: STATEMENT },
    );
    render(<App api={api} />);

    await within(await screen.findByLabelText("Customer")).findByRole("option", { name: "Kothari Trading" });
    await userEvent.selectOptions(screen.getByLabelText("Customer"), "c1");
    await screen.findByRole("table", { name: "Statement sheet" });
    await userEvent.click(screen.getByRole("button", { name: "Only what is pending" }));

    const table = await screen.findByRole("table", { name: "Statement sheet" });
    expect(await within(table).findByRole("columnheader", { name: "Pending" })).toBeInTheDocument();
    expect(within(table).getByText("555.00")).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/parties/c1/statement-sheet").at(-1)!.query).toContain(
      "view=pending",
    );
    expect(screen.getByLabelText("Also show bills already paid")).toBeInTheDocument();
  });

  it("switches to suppliers and downloads the Excel file for the same choices", async () => {
    const { api, calls } = sheetApi();
    render(<App api={api} />);

    await within(await screen.findByLabelText("Customer")).findByRole("option", { name: "Kothari Trading" });
    await userEvent.selectOptions(screen.getByLabelText("Customer"), "c1");
    await screen.findByRole("table", { name: "Statement sheet" });
    await userEvent.click(screen.getByRole("button", { name: "Download Excel" }));

    await waitFor(() => expect(calls.some((c) => c.path === "/parties/c1/statement-sheet/file")).toBe(true));
    const file = calls.find((c) => c.path === "/parties/c1/statement-sheet/file")!;
    expect(file.query).toContain("format=xlsx");
    expect(file.query).toContain("side=customer");
    expect(decodeURIComponent(file.query)).toContain("columns=date,invoice,paid_for,bill,paid,balance");

    await userEvent.click(screen.getByRole("button", { name: "Suppliers" }));
    expect(screen.getByLabelText("Supplier")).toHaveValue("");
    expect(screen.getByText("Choose a customer or supplier to see the sheet.")).toBeInTheDocument();
  });
});
