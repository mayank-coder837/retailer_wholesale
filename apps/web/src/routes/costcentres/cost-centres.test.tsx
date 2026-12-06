import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it } from "vitest";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { shopApi } from "@/test/shop-api";

const SHOP = {
  id: "cc1",
  business_id: "b1",
  code: "SHOP1",
  name_en: "Deira shop",
  name_ar: "محل ديرة",
  archived_at: null,
};

const PROFIT = {
  business_id: "b1",
  date_from: "2026-12-01",
  date_to: "2026-12-04",
  centres: [
    {
      cost_centre_id: "cc1",
      code: "SHOP1",
      name_en: "Deira shop",
      name_ar: "محل ديرة",
      sales: "1000.0000",
      cost_of_goods_sold: "600.0000",
      gross_profit: "400.0000",
      other_income: "0.0000",
      expenses: "150.0000",
      net_profit: "250.0000",
    },
    {
      cost_centre_id: null,
      code: null,
      name_en: "No cost centre",
      name_ar: "بلا مركز",
      sales: "200.0000",
      cost_of_goods_sold: "0.0000",
      gross_profit: "200.0000",
      other_income: "0.0000",
      expenses: "50.0000",
      net_profit: "150.0000",
    },
  ],
  net_profit: "400.0000",
};

function ccApi(overrides: Record<string, unknown> = {}) {
  return shopApi({
    signedIn: true,
    "GET /cost-centres": { status: 200, body: [SHOP] },
    "GET /reports/profit-by-cost-centre": { status: 200, body: PROFIT },
    ...overrides,
  } as Parameters<typeof shopApi>[0]);
}

describe("Cost centres", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    window.location.hash = "#/cost-centres";
  });

  it("lists the centres and shows profit by centre adding up to the total", async () => {
    const { api } = ccApi();
    render(<App api={api} />);

    const list = await screen.findByRole("region", { name: "Cost centres" });
    expect(await within(list).findByText("Deira shop")).toBeInTheDocument();
    const report = await screen.findByRole("region", { name: "Profit by cost centre" });
    expect(await within(report).findByText("250.00")).toBeInTheDocument();
    expect(within(report).getByText("No cost centre")).toBeInTheDocument();
    expect(within(report).getByTestId("centres-total")).toHaveTextContent("400.00");
  });

  it("adds a cost centre and archives one", async () => {
    const { api, calls } = ccApi({
      "POST /cost-centres": { status: 201, body: { ...SHOP, id: "cc2", code: "VAN1" } },
      "PATCH /cost-centres/cc1": { status: 200, body: { ...SHOP, archived_at: "2026-12-04T00:00:00Z" } },
    });
    render(<App api={api} />);

    await screen.findByText("Deira shop");
    await userEvent.type(screen.getByLabelText("Code"), "VAN1");
    await userEvent.type(screen.getByLabelText("Name in English"), "Van route");
    await userEvent.type(screen.getByLabelText("Name in Arabic"), "خط السيارة");
    await userEvent.click(screen.getByRole("button", { name: "Add the cost centre" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.path === "/cost-centres")?.body).toEqual({
        business_id: "b1",
        code: "VAN1",
        name_en: "Van route",
        name_ar: "خط السيارة",
      }),
    );

    await userEvent.click(screen.getByRole("button", { name: "Archive Deira shop" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH" && c.path === "/cost-centres/cc1")?.body).toEqual({
        archived: true,
      }),
    );
  });
});
