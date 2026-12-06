import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const request = (over: Record<string, unknown> = {}) => ({
  id: "r1",
  business_id: "b1",
  document_id: "d1",
  doc_type: "sales_invoice",
  requested_by: "u2",
  doc_total: "6200.0000",
  status: "pending",
  decided_by: null,
  decided_at: null,
  decision_reason: null,
  created_at: "2026-12-01T08:30:00Z",
  ...over,
});

const RULE = {
  id: "ru1",
  business_id: "b1",
  doc_type: "purchase_order",
  threshold: "10000.0000",
  active: true,
  allow_self_approval: false,
};

describe("Approvals screen", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/approvals";
  });

  it("lists what waits for approval, linked to the document, and approves with a reason", async () => {
    let requests = [request()];
    const { api, calls } = shopApi({
      signedIn: true,
      "GET /approvals/requests": () => ({ status: 200, body: requests }),
      "GET /approvals/rules": { status: 200, body: [] },
      "POST /approvals/requests/r1/approve": (body) => {
        // Approved, so it leaves the "waiting" list the screen asks for.
        requests = [];
        return {
          status: 200,
          body: request({ status: "approved", decision_reason: (body as { reason: string }).reason }),
        };
      },
    });
    render(<App api={api} />);

    const card = await screen.findByTestId("request-r1");
    expect(within(card).getByRole("link", { name: "Sales invoice" })).toHaveAttribute("href", "/#/sales/d1");
    expect(card).toHaveTextContent("AED 6,200.00");
    expect(calls.find((c) => c.path === "/approvals/requests")?.query).toContain("request_status=pending");

    await userEvent.type(within(card).getByLabelText("Reason (optional)"), "Customer is on contract");
    await userEvent.click(within(card).getByRole("button", { name: "Approve" }));

    await waitFor(() =>
      expect(calls.find((c) => c.path === "/approvals/requests/r1/approve")?.body).toEqual({
        reason: "Customer is on contract",
      }),
    );
    // The waiting list is read again; with the request approved it is empty.
    expect(await screen.findByText("Nothing is waiting for approval.")).toBeInTheDocument();
  });

  it("shows the API's reason when a request cannot be answered", async () => {
    const { api } = shopApi({
      signedIn: true,
      "GET /approvals/requests": { status: 200, body: [request()] },
      "GET /approvals/rules": { status: 200, body: [] },
      "POST /approvals/requests/r1/reject": { status: 409, body: { code: "cannot_approve_own_request" } },
    });
    render(<App api={api} />);

    const card = await screen.findByTestId("request-r1");
    await userEvent.click(within(card).getByRole("button", { name: "Reject" }));

    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Someone else must approve this request.",
    );
  });

  it("shows the rules and adds one for a kind of document", async () => {
    const { api, calls } = shopApi({
      signedIn: true,
      "GET /approvals/requests": { status: 200, body: [] },
      "GET /approvals/rules": { status: 200, body: [RULE] },
      "PUT /approvals/rules": { status: 200, body: { ...RULE, id: "ru2", doc_type: "sales_invoice" } },
    });
    render(<App api={api} />);

    const rules = await screen.findByRole("region", { name: "Approval rules" });
    expect(await within(rules).findByText("Above AED 10,000.00")).toBeInTheDocument();
    expect(
      within(rules).getByRole("button", { name: "Remove the rule for Purchase order" }),
    ).toBeInTheDocument();

    await userEvent.selectOptions(within(rules).getByLabelText("Kind of document"), "sales_invoice");
    await userEvent.type(within(rules).getByLabelText("Needs approval above (AED)"), "5000");
    await userEvent.click(within(rules).getByRole("checkbox"));
    await userEvent.click(within(rules).getByRole("button", { name: "Save rule" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PUT" && c.path === "/approvals/rules")?.body).toEqual({
        business_id: "b1",
        doc_type: "sales_invoice",
        threshold: "5000",
        allow_self_approval: true,
        active: true,
      }),
    );
  });

  it("works in Arabic", async () => {
    await setLanguage("ar");
    const { api } = shopApi({
      signedIn: true,
      "GET /approvals/requests": { status: 200, body: [request()] },
      "GET /approvals/rules": { status: 200, body: [] },
    });
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "الموافقات" })).toBeInTheDocument();
    const card = await screen.findByTestId("request-r1");
    expect(within(card).getByRole("link", { name: "فاتورة مبيعات" })).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "موافقة" })).toBeInTheDocument();
  });
});
