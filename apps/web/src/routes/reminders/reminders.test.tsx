import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const POLICY = {
  id: "p1",
  business_id: "b1",
  enabled: true,
  stages_days: [1, 7, 14, 30],
  channel: "whatsapp",
  language: "en",
  min_amount: "0.0000",
};

const CUSTOMER = {
  id: "c1",
  code: "C0001",
  name_en: "Gulf Fabrics LLC",
  name_ar: "الخليج للأقمشة",
  is_customer: true,
  is_supplier: false,
  archived_at: null,
};

const REMINDER = {
  id: "r1",
  business_id: "b1",
  party_id: "c1",
  channel: "whatsapp",
  kind: "overdue",
  recipient: "+971500000000",
  language: "en",
  body: "Dear Gulf Fabrics, AED 15,750.00 is overdue.",
  automatic: true,
  stage_days: 7,
  oldest_due_date: "2026-11-18",
  overdue_total: "15750.0000",
  status: "sent",
  provider: "recording",
  external_id: null,
  detail: null,
  sent_at: "2026-12-01T08:00:00Z",
  created_at: "2026-12-01T08:00:00Z",
};

function remindersApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /reminders/policy": { status: 200, body: POLICY },
    "GET /reminders": { status: 200, body: [REMINDER] },
    "GET /parties": { status: 200, body: [CUSTOMER] },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Collection reminders", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/reminders";
  });

  it("shows the policy, says messages are only recorded, and lists what was sent by customer", async () => {
    const { api } = remindersApi();
    render(<App api={api} />);

    expect(
      await screen.findByText(/recorded here until a WhatsApp or e-mail service is connected/),
    ).toBeInTheDocument();
    expect(await screen.findByLabelText("Days after the due date")).toHaveValue("1, 7, 14, 30");
    const item = await screen.findByTestId("reminder-r1");
    expect(within(item).getByText("Gulf Fabrics LLC")).toBeInTheDocument();
    expect(item).toHaveTextContent("AED 15,750.00");
    expect(item).toHaveTextContent("Dear Gulf Fabrics, AED 15,750.00 is overdue.");
  });

  it("saves the policy with the days as numbers, and refuses duplicate days", async () => {
    const { api, calls } = remindersApi({ "PUT /reminders/policy": { status: 200, body: POLICY } });
    render(<App api={api} />);

    const days = await screen.findByLabelText("Days after the due date");
    await userEvent.clear(days);
    await userEvent.type(days, "3, 3");
    expect(screen.getByRole("button", { name: "Save settings" })).toBeDisabled();
    expect(screen.getByText(/up to 8 different days/)).toBeInTheDocument();

    await userEvent.clear(days);
    await userEvent.type(days, "3, 10");
    await userEvent.selectOptions(screen.getByLabelText("Send by"), "email");
    await userEvent.click(screen.getByRole("button", { name: "Save settings" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT" && c.path === "/reminders/policy")?.body).toEqual({
        business_id: "b1",
        enabled: true,
        stages_days: [3, 10],
        channel: "email",
        language: "en",
        min_amount: "0",
      }),
    );
  });

  it("runs the reminders and reports what happened", async () => {
    const { api } = remindersApi({
      "POST /reminders/run": {
        status: 200,
        body: { as_of: "2026-12-02", sent: 2, skipped: 1, failed: 0, already_reminded: 3, not_due_yet: 4 },
      },
    });
    render(<App api={api} />);

    await userEvent.click(await screen.findByRole("button", { name: "Run reminders now" }));

    expect(
      await screen.findByText(
        /2 reminded, 3 already reminded at this stage, 4 not due yet, 1 without a number or address, 0 failed/,
      ),
    ).toBeInTheDocument();
  });

  it("reminds one customer now, and explains when they owe nothing", async () => {
    const { api, calls } = remindersApi({
      "POST /reminders/parties/c1/send": { status: 409, body: { code: "nothing_overdue" } },
    });
    render(<App api={api} />);

    await screen.findByRole("option", { name: "Gulf Fabrics LLC" });
    await userEvent.click(screen.getByRole("button", { name: "Send a reminder now" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("This customer has nothing overdue.");
    expect(calls.find((c) => c.path === "/reminders/parties/c1/send")?.body).toEqual({ business_id: "b1" });
  });

  it("sends a statement of account to one customer and records it", async () => {
    const statement = {
      ...REMINDER,
      id: "r2",
      kind: "statement",
      automatic: false,
      stage_days: null,
      overdue_total: "1050.0000",
      body: "Statement of account from Al Noor: AED 1,050.00 is due.",
    };
    const { api, calls } = remindersApi({
      "POST /reminders/parties/c1/statement": { status: 201, body: statement },
    });
    render(<App api={api} />);

    await screen.findByRole("option", { name: "Gulf Fabrics LLC" });
    await userEvent.click(screen.getByRole("button", { name: "Send a statement of account" }));

    expect(await screen.findByText("Statement recorded: AED 1,050.00 due.")).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/reminders/parties/c1/statement")?.body).toEqual({
      business_id: "b1",
    });
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    const { api } = remindersApi();
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "تذكيرات التحصيل" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "شغّل التذكيرات الآن" })).toBeInTheDocument();
  });
});
