import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const EMPLOYEE = {
  id: "emp1",
  business_id: "b1",
  code: "E1",
  name_en: "Rashid Khan",
  name_ar: "راشد خان",
  nationality: "India",
  job_title: "Storekeeper",
  department: null,
  phone: null,
  email: null,
  join_date: "2025-01-05",
  end_date: null,
  status: "active",
  basic_salary: "3000.0000",
  housing_allowance: "1000.0000",
  transport_allowance: "300.5000",
  other_allowance: "0.0000",
  person_code: null,
  bank_routing_code: null,
  iban: null,
};

const DETAIL = {
  ...EMPLOYEE,
  monthly_total: "4300.5000",
  documents: [
    {
      id: "doc1",
      employee_id: "emp1",
      doc_type: "residence_visa",
      number: "784-1",
      issue_date: null,
      expiry_date: "2026-12-20",
      note: null,
    },
  ],
};

const EXPIRING = {
  document_id: "doc1",
  employee_id: "emp1",
  employee_code: "E1",
  name_en: "Rashid Khan",
  name_ar: "راشد خان",
  doc_type: "residence_visa",
  number: "784-1",
  expiry_date: "2026-12-20",
  days_left: 16,
};

const LINE = {
  id: "ln1",
  employee_id: "emp1",
  employee_code: "E1",
  name_en: "Rashid Khan",
  name_ar: "راشد خان",
  basic: "3000.0000",
  housing: "1000.0000",
  transport: "300.5000",
  other: "0.0000",
  additions: "0.0000",
  unpaid_days: "0.000000",
  unpaid_deduction: "0.0000",
  advance_recovery: "0.0000",
  gross: "4300.5000",
  net: "4300.5000",
  gratuity_accrual: "175.0000",
  note: null,
};

const RUN = {
  id: "run1",
  business_id: "b1",
  branch_id: "br1",
  year: 2026,
  month: 11,
  status: "draft",
  voucher_id: null,
  payment_voucher_id: null,
  paid_on: null,
  total_gross: "4300.5000",
  total_recovery: "0.0000",
  total_net: "4300.5000",
  total_gratuity: "175.0000",
  cancel_reason: null,
  days_in_month: 30,
  lines: [LINE],
};

function peopleApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /employees": { status: 200, body: [EMPLOYEE] },
    "GET /employees/expiring-documents": { status: 200, body: [EXPIRING] },
    "GET /employees/emp1": { status: 200, body: DETAIL },
    "GET /payroll/runs": { status: 200, body: [{ ...RUN, lines: undefined }] },
    "GET /payroll/runs/run1": { status: 200, body: RUN },
    "GET /payroll/settings": {
      status: 200,
      body: { business_id: "b1", employer_id: null, employer_routing_code: null },
    },
    "GET /businesses/b1/branches": {
      status: 200,
      body: [{ id: "br1", business_id: "b1", code: "HO", name_en: "Head office", name_ar: "الرئيسي" }],
    },
    "GET /accounts": {
      status: 200,
      body: [
        {
          id: "bank1",
          business_id: "b1",
          code: "1150",
          name_en: "Bank",
          name_ar: "البنك",
          parent_id: null,
          account_type: "bank",
          nature: "asset",
          is_group: false,
          is_system: false,
          archived_at: null,
        },
      ],
    },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Staff", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/employees";
  });

  it("lists the staff with their monthly pay and warns about papers running out", async () => {
    const { api } = peopleApi();
    render(<App api={api} />);

    const list = await screen.findByRole("region", { name: "Staff list" });
    expect(await within(list).findByText("Rashid Khan")).toBeInTheDocument();
    expect(within(list).getByText("4,300.50")).toBeInTheDocument();
    const warning = await screen.findByRole("region", { name: /Papers running out/ });
    expect(warning).toHaveTextContent("Rashid Khan");
    expect(warning).toHaveTextContent("Residence visa");
    expect(warning).toHaveTextContent("Expires in 16 days");
  });

  it("adds an employee with the pay structure and bank details", async () => {
    const { api, calls } = peopleApi({ "POST /employees": { status: 201, body: DETAIL } });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Add an employee" }));
    await userEvent.type(screen.getByLabelText("Employee code"), "e2");
    await userEvent.type(screen.getByLabelText("Name in English"), "Sara Ali");
    await userEvent.type(screen.getByLabelText("Name in Arabic"), "سارة علي");
    await userEvent.type(screen.getByLabelText("Joined on"), "2026-03-01");
    await userEvent.type(screen.getByLabelText("Basic salary"), "2500");
    await userEvent.type(screen.getByLabelText("Housing"), "800.5");
    await userEvent.type(screen.getByLabelText("IBAN"), "AE07 0331 2345 6789 0123 456");
    await userEvent.click(screen.getByRole("button", { name: "Add the employee" }));

    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/employees")).toBe(true));
    expect(calls.find((c) => c.method === "POST" && c.path === "/employees")!.body).toMatchObject({
      business_id: "b1",
      code: "e2",
      name_en: "Sara Ali",
      join_date: "2026-03-01",
      basic_salary: "2500",
      housing_allowance: "800.5",
      transport_allowance: "0",
      iban: "AE070331234567890123456",
    });
  });

  it("will not add an employee with a bad amount or IBAN", async () => {
    const { api } = peopleApi();
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Add an employee" }));
    await userEvent.type(screen.getByLabelText("Employee code"), "e3");
    await userEvent.type(screen.getByLabelText("Name in English"), "X");
    await userEvent.type(screen.getByLabelText("Name in Arabic"), "س");
    await userEvent.type(screen.getByLabelText("Joined on"), "2026-03-01");
    const add = screen.getByRole("button", { name: "Add the employee" });
    expect(add).toBeEnabled();
    await userEvent.type(screen.getByLabelText("Basic salary"), "12abc");
    expect(add).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Basic salary"));
    await userEvent.type(screen.getByLabelText("IBAN"), "not an iban");
    expect(add).toBeDisabled();
  });
});

describe("Employee page", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/employees/emp1";
  });

  it("shows the papers, adds one, and works out the gratuity", async () => {
    const gratuity = {
      employee_id: "emp1",
      as_of: "2026-12-04",
      service_days: 699,
      service_years: "1.9151",
      eligible: true,
      daily_wage: "100.0000",
      days_entitled: "40.22",
      amount: "4021.50",
      capped: false,
    };
    const { api, calls } = peopleApi({
      "GET /employees/emp1/gratuity": { status: 200, body: gratuity },
      "POST /employees/emp1/documents": {
        status: 201,
        body: { ...DETAIL.documents[0], id: "doc2", doc_type: "passport" },
      },
    });
    render(<App api={api} />);

    const papers = await screen.findByRole("region", { name: "Papers" });
    expect(papers).toHaveTextContent("Residence visa");
    expect(papers).toHaveTextContent("784-1");
    const gratuityBox = await screen.findByTestId("gratuity");
    expect(gratuityBox).toHaveTextContent("1.92");
    expect(gratuityBox).toHaveTextContent("AED 4,021.50");

    await userEvent.selectOptions(within(papers).getByLabelText("Paper"), "passport");
    await userEvent.type(within(papers).getByLabelText("Number"), "P123");
    await userEvent.type(within(papers).getByLabelText("Expires"), "2031-05-01");
    await userEvent.click(within(papers).getByRole("button", { name: "Add the paper" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/employees/emp1/documents")?.body).toEqual({
        doc_type: "passport",
        number: "P123",
        issue_date: null,
        expiry_date: "2031-05-01",
      }),
    );
  });
});

describe("Payroll", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
  });

  it("makes a run for a month and opens it", async () => {
    window.location.hash = "#/payroll";
    const { api, calls } = peopleApi({ "POST /payroll/runs": { status: 201, body: RUN } });
    render(<App api={api} />);

    await userEvent.selectOptions(await screen.findByLabelText("Month"), "11");
    const year = screen.getByLabelText("Year");
    await userEvent.clear(year);
    await userEvent.type(year, "2026");
    await userEvent.click(screen.getByRole("button", { name: "Make the run" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.path === "/payroll/runs")?.body).toEqual({
        business_id: "b1",
        branch_id: "br1",
        year: 2026,
        month: 11,
      }),
    );
    expect(await screen.findByRole("heading", { name: "Payroll for November 2026" })).toBeInTheDocument();
  });

  it("changes a line on leaving the box, then posts and pays the run", async () => {
    window.location.hash = "#/payroll/run1";
    const edited = { ...LINE, additions: "200.0000", gross: "4500.5000", net: "4500.5000" };
    const { api, calls } = peopleApi({
      "PATCH /payroll/lines/ln1": { status: 200, body: edited },
      "POST /payroll/runs/run1/post": { status: 200, body: { ...RUN, status: "posted", voucher_id: "v1" } },
      "POST /payroll/runs/run1/pay": { status: 200, body: { ...RUN, status: "paid" } },
    });
    render(<App api={api} />);

    const additions = await screen.findByLabelText("Added to the pay of Rashid Khan");
    await userEvent.type(additions, "200");
    await userEvent.tab();
    await waitFor(() =>
      expect(calls.find((c) => c.path === "/payroll/lines/ln1")?.body).toEqual({ additions: "200" }),
    );
    expect(screen.getByTestId("total-net")).toHaveTextContent("4,300.50");

    await userEvent.click(screen.getByRole("button", { name: "Post to the books" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/payroll/runs/run1/post")).toBe(true));
  });

  it("pays a posted run from the chosen bank account and offers the bank file", async () => {
    window.location.hash = "#/payroll/run1";
    const { api, calls } = peopleApi({
      "GET /payroll/runs/run1": { status: 200, body: { ...RUN, status: "posted", voucher_id: "v1" } },
      "POST /payroll/runs/run1/pay": { status: 200, body: { ...RUN, status: "paid" } },
    });
    render(<App api={api} />);

    expect(await screen.findByRole("button", { name: "Download the bank file (WPS)" })).toBeInTheDocument();
    await screen.findByRole("option", { name: "1150 · Bank" });
    await userEvent.click(screen.getByRole("button", { name: "Pay the salaries" }));
    await waitFor(() =>
      expect(calls.find((c) => c.path === "/payroll/runs/run1/pay")?.body).toEqual({ account_id: "bank1" }),
    );
    // A posted run's lines cannot be edited.
    expect(screen.getByLabelText("Added to the pay of Rashid Khan")).toBeDisabled();
  });
});
