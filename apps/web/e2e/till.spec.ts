import { expect, test, type APIRequestContext } from "@playwright/test";

// P2.10 till screen, against the real API and database: set up a till, open a shift, ring up a sale of two metres
// at a typed price with VAT, take cash and give change, then see the X report and close the shift with a count.
// Needs the API at VITE_API_URL (default http://localhost:8000).

const API = process.env.VITE_API_URL ?? "http://localhost:8000";
const PASSWORD = "correct horse battery";

async function shop(request: APIRequestContext) {
  const email = `till-${Date.now()}-${Math.floor(Math.random() * 1e6)}@e2e.ae`;
  const signup = await request.post(`${API}/auth/signup`, {
    data: {
      email,
      password: PASSWORD,
      full_name: "Till Owner",
      tenant_name: "Till Trading",
      business: {
        legal_name_en: "Till Trading LLC",
        legal_name_ar: "شركة الصندوق",
        vat_registered: true,
        trn: "100000000000003",
      },
      head_office: { code: "HO", name_en: "Head office", name_ar: "الرئيسي", emirate: "dubai" },
      client: "web",
    },
  });
  expect(signup.ok()).toBeTruthy();
  const headers = { Authorization: `Bearer ${(await signup.json()).access_token}` };
  const get = async (path: string) => (await request.get(`${API}${path}`, { headers })).json();
  const business = (await get("/businesses"))[0].id as string;
  const branch = (await get(`/businesses/${business}/branches`))[0].id as string;
  const warehouse = (await get(`/branches/${branch}/warehouses`))[0].id as string;
  const product = await request.post(`${API}/products`, {
    headers,
    data: { sku: "POP", name_en: "Poplin fabric", name_ar: "قماش بوبلين", base_unit: "m" },
  });
  const variant = (await product.json()).variants[0].id as string;
  const stock = await request.post(`${API}/stock-documents?post=true`, {
    headers,
    data: {
      doc_type: "stock_adjustment",
      business_id: business,
      branch_id: branch,
      doc_date: new Date().toISOString().slice(0, 10),
      warehouse_id: warehouse,
      lines: [{ variant_id: variant, unit: "m", qty: "100", direction: "in", unit_cost: "6" }],
    },
  });
  expect(stock.ok()).toBeTruthy();
  return { email };
}

test("a sale at the till: price, VAT, cash and change; the X report and the closing count", async ({
  page,
  request,
}) => {
  const { email } = await shop(request);

  await page.goto("/#/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Till Owner" })).toBeVisible();

  // The first till: stock from the main warehouse, cash in the cash account.
  await page.goto("/#/till");
  await page.getByRole("button", { name: "Create the till" }).click();

  // Open the shift with a float of 100.
  await page.getByLabel("Opening float (AED)").fill("100");
  await page.getByRole("button", { name: "Open the shift" }).click();
  await expect(page.getByRole("heading", { name: "Shift so far (X report)" })).toBeVisible();

  // Two metres at 10.00 plus 5% VAT is 21.00; the customer hands over 30.
  await page.getByLabel("Find an item").fill("Poplin");
  await page.getByRole("button", { name: /Poplin fabric/ }).click();
  await page.getByLabel("Quantity of Poplin fabric").fill("2");
  await page.getByLabel("Price of Poplin fabric").fill("10");
  await expect(page.getByTestId("till-total")).toHaveText("21.00");
  await page.getByLabel("Cash handed over (AED)").fill("30");
  await expect(page.getByRole("status")).toContainText("Change: AED 9.00");
  await page.getByRole("button", { name: "Complete the sale" }).click();

  await expect(page.getByTestId("change-due")).toContainText("Give change: AED 9.00");
  // The receipt slip printed for the roll holds the number too, so look in the sale-complete panel.
  await expect(
    page.getByRole("region", { name: "Sale complete" }).getByText(/INV-\d{4}-\d{5}/),
  ).toBeVisible();
  await page.getByRole("button", { name: "New sale" }).click();

  // The X report now has the sale: 21.00 sold, 21.00 kept in cash after change, 9.00 given back.
  await expect(page.getByTestId("x-sales")).toContainText("1");
  await expect(page.getByTestId("x-total")).toContainText("21.00");
  await expect(page.getByTestId("x-cash")).toContainText("21.00");
  await expect(page.getByTestId("x-changeGiven")).toContainText("9.00");
  // The drawer should hold the float plus the cash kept: 121.00.
  await expect(page.getByTestId("x-expectedCash")).toContainText("121.00");

  // Close with 120 counted: short by 1.00.
  await page.getByRole("button", { name: "Close the shift" }).click();
  await page.getByLabel("Counted (AED)").fill("120");
  await page.getByRole("button", { name: "Close and save" }).click();
  await expect(page.getByText("The drawer is short by AED 1.00.")).toBeVisible();
});
