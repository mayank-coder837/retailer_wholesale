import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const BANK = {
  id: "bank1",
  business_id: "b1",
  code: "1150",
  name_en: "Emirates NBD",
  name_ar: "بنك الإمارات دبي الوطني",
  parent_id: null,
  account_type: "bank",
  nature: "asset",
  is_group: false,
  is_system: false,
  archived_at: null,
};
const CASH = { ...BANK, id: "cash1", code: "1100", name_en: "Cash", account_type: "cash" };

const STATEMENT = {
  id: "s1",
  business_id: "b1",
  account_id: "bank1",
  filename: "nov.csv",
  date_from: "2026-11-01",
  date_to: "2026-11-30",
  opening_balance: "0.0000",
  closing_balance: "8000.0000",
};

const sline = (over: Record<string, unknown> = {}) => ({
  id: "sl1",
  statement_id: "s1",
  line_no: 1,
  line_date: "2026-11-29",
  description: "TRF Deira Gift",
  reference: "RV188",
  amount: "8000.0000",
  matched_line_id: null,
  matched_at: null,
  ...over,
});

const REC = {
  business_id: "b1",
  account_id: "bank1",
  as_of: "2026-12-02",
  statement_closing: "8000.0000",
  book_balance: "5000.0000",
  unmatched_statement_total: "8000.0000",
  unmatched_book_total: "5000.0000",
  adjusted_bank: "13000.0000",
  adjusted_book: "13000.0000",
  difference: "0.0000",
  reconciled: true,
};

const BOOK = (id: string, amount: string, number: string) => ({
  line_id: id,
  entry_date: "2026-11-29",
  amount,
  narration: "Receipt",
  number,
  doc_type: "receipt",
});

function bankApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /accounts": { status: 200, body: [CASH, BANK] },
    "GET /bank/accounts/bank1/reconciliation": { status: 200, body: REC },
    "GET /bank/statements": { status: 200, body: [STATEMENT] },
    "GET /bank/accounts/bank1/unmatched-book-lines": {
      status: 200,
      body: [BOOK("bl1", "8000.0000", "RV-0188"), BOOK("bl2", "1200.0000", "RV-0190")],
    },
    "GET /bank/statements/s1": { status: 200, body: { ...STATEMENT, lines: [sline()] } },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Bank matching", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/bank";
  });

  it("offers only bank accounts and shows whether the bank agrees with the books", async () => {
    const { api } = bankApi();
    render(<App api={api} />);

    const account = await screen.findByLabelText("Bank account");
    expect(within(account).getAllByRole("option")).toHaveLength(1);
    expect(within(account).getByRole("option", { name: /Emirates NBD/ })).toBeInTheDocument();
    expect(await screen.findByText("Agrees")).toBeInTheDocument();
    expect(screen.getByTestId("rec-statementClosing")).toHaveTextContent("8,000.00");
    expect(screen.getByTestId("rec-bookBalance")).toHaveTextContent("5,000.00");
  });

  it("matches a statement line to the book entry of the same amount", async () => {
    const { api, calls } = bankApi({
      "POST /bank/lines/sl1/match": { status: 200, body: sline({ matched_line_id: "bl1" }) },
    });
    render(<App api={api} />);

    const row = await screen.findByTestId("line-sl1");
    expect(row).toHaveTextContent("TRF Deira Gift");
    const choice = within(row).getByLabelText("Book entry for the statement line of 2026-11-29");
    // Only the entry for the same amount is offered, never the 1,200.00 one.
    expect(within(choice).getAllByRole("option")).toHaveLength(1);
    expect(within(choice).getByRole("option", { name: /RV-0188/ })).toBeInTheDocument();

    await userEvent.click(within(row).getByRole("button", { name: "Match" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/bank/lines/sl1/match")?.body).toEqual({ book_line_id: "bl1" }),
    );
  });

  it("shows a matched line with an undo, and undoes it", async () => {
    const { api, calls } = bankApi({
      "GET /bank/statements/s1": {
        status: 200,
        body: {
          ...STATEMENT,
          lines: [sline({ matched_line_id: "bl1", matched_at: "2026-12-01T10:00:00Z" })],
        },
      },
      "POST /bank/lines/sl1/unmatch": { status: 200, body: sline() },
    });
    render(<App api={api} />);

    const row = await screen.findByTestId("line-sl1");
    expect(within(row).getByText("Matched")).toBeInTheDocument();
    await userEvent.click(within(row).getByRole("button", { name: "Undo" }));

    await waitFor(() => expect(calls.some((c) => c.path === "/bank/lines/sl1/unmatch")).toBe(true));
  });

  it("matches automatically and reports how many lines matched", async () => {
    const { api } = bankApi({
      "POST /bank/statements/s1/auto-match": {
        status: 200,
        body: { matched: 1, unmatched_statement_lines: 0 },
      },
    });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Match automatically" }));

    expect(await screen.findByText("1 line matched")).toBeInTheDocument();
  });

  it("imports a statement file with its balances and says what was read", async () => {
    const { api, calls } = bankApi({
      "POST /bank/statements": {
        status: 201,
        body: { statement: STATEMENT, lines: 12, duplicates_skipped: 2, auto_matched: 9 },
      },
    });
    render(<App api={api} />);

    const file = new File(["Date,Amount\n2026-11-29,8000"], "nov.csv", { type: "text/csv" });
    await userEvent.upload(await screen.findByLabelText("Statement file"), file);
    await userEvent.type(screen.getByLabelText("Closing balance (optional)"), "8000");
    await userEvent.click(screen.getByRole("button", { name: "Import statement" }));

    expect(
      await screen.findByText(/12 lines read, 2 already imported before, 9 matched/),
    ).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.path === "/bank/statements")?.body).toMatchObject({
      business_id: "b1",
      account_id: "bank1",
      file: expect.stringMatching(/^\[file /),
      closing_balance: "8000",
    });
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    const { api } = bankApi();
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "مطابقة البنك" })).toBeInTheDocument();
    expect(await screen.findByText("متفق")).toBeInTheDocument();
  });
});
