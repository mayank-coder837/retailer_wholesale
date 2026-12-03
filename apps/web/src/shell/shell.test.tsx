import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import en from "@/i18n/en.json";
import ar from "@/i18n/ar.json";

import { App } from "@/app";
import { initI18n, setLanguage } from "@/i18n";
import { UNREACHABLE } from "@/test/fake-api";
import { BUSINESSES, ME, shopApi, TOKEN } from "@/test/shop-api";

function desktopBridge(stored: string | null) {
  const session = {
    getRefreshToken: vi.fn(async () => stored),
    setRefreshToken: vi.fn(async () => undefined),
    clear: vi.fn(async () => undefined),
  };
  window.smartbiz = { apiUrl: "http://api.test", isDesktop: true, session };
  return session;
}

describe("App shell", () => {
  beforeAll(async () => {
    await initI18n();
  });

  beforeEach(async () => {
    await setLanguage("en");
    localStorage.clear();
    window.location.hash = "#/dashboard";
  });

  afterEach(() => {
    delete window.smartbiz;
  });

  it("sends signed-out users to the login page", async () => {
    const { api } = shopApi();
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("fills the dashboard tiles from today's figures", async () => {
    const { api } = shopApi({
      signedIn: true,
      "GET /reports/dashboard": {
        status: 200,
        body: {
          business_id: "b1",
          as_of: "2026-11-27",
          sales_today: "5000.0000",
          receivables: "12345.5000",
          after_pdc: "10000.0000",
          cheques_due_count: 2,
          cheques_due_amount: "2500.0000",
          cash_bank: "-120.0000",
          low_stock_items: 3,
        },
      },
    });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    await waitFor(() => expect(screen.getByTestId("kpi-salesToday")).toHaveTextContent("5,000.00"));
    expect(screen.getByTestId("kpi-receivables")).toHaveTextContent("12,345.50");
    expect(screen.getByTestId("kpi-afterPdc")).toHaveTextContent("10,000.00");
    expect(screen.getByTestId("kpi-chequesDue")).toHaveTextContent("2,500.00");
    expect(screen.getByTestId("kpi-chequesDue")).toHaveTextContent("2 cheques");
    expect(screen.getByTestId("kpi-cashBank")).toHaveTextContent("-120.00");
    expect(screen.getByTestId("kpi-lowStock")).toHaveTextContent("3");
  });

  it("lists every feature in six dropdown groups on the right, closed until opened", async () => {
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    const rail = screen.getByRole("navigation", { name: "All features" });
    const groups = within(rail).getAllByRole("button", { expanded: false });
    expect(groups.map((g) => g.textContent?.replace(/\s+/g, " "))).toEqual([
      expect.stringContaining("Procurement"),
      expect.stringContaining("Inventory"),
      expect.stringContaining("Sales & Distribution"),
      expect.stringContaining("Finance & Banking"),
      expect.stringContaining("Reports & Compliance"),
      expect.stringContaining("Administration"),
    ]);
    expect(within(rail).queryByRole("link", { name: "Stock on hand" })).toBeNull();

    await userEvent.click(within(rail).getByRole("button", { name: /^2\s*Inventory/ }));
    const stock = within(rail).getByRole("link", { name: "Stock on hand" });
    expect(stock.getAttribute("href")).toMatch(/\/inventory\/stock$/);
    // A feature that is not built yet still has somewhere to go, and says so.
    expect(
      within(rail)
        .getByRole("link", { name: /Barcode labels/ })
        .getAttribute("href"),
    ).toMatch(/\/soon\/barcodeLabels$/);
    expect(within(rail).getByRole("link", { name: "Stock count" }).getAttribute("href")).toMatch(
      /\/stock-counts$/,
    );
    await userEvent.click(within(rail).getByRole("button", { name: /^2\s*Inventory/ }));
    expect(within(rail).queryByRole("link", { name: "Stock on hand" })).toBeNull();
  });

  it("opens the group that holds the current page and shows what each feature opens", async () => {
    window.location.hash = "#/accounts/vat-return";
    const { api } = shopApi({
      signedIn: true,
      "GET /vat-returns/draft": { status: 200, body: { boxes: [], lines: [] } },
    });
    render(<App api={api} />);
    const rail = await screen.findByRole("navigation", { name: "All features" });

    const here = await within(rail).findByRole("link", { name: "VAT return" });
    expect(here).toHaveAttribute("aria-current", "page");
    const cheques = screen.queryByRole("link", { name: "Post-dated cheques" });
    expect(cheques).toBeNull(); // the Finance & Banking group stays closed
  });

  it("filters the rail from the search box, opening every group with a match", async () => {
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    await userEvent.type(screen.getByRole("searchbox", { name: /Find a feature/ }), "cheque");
    const rail = screen.getByRole("navigation", { name: "All features" });

    expect(within(rail).getByRole("link", { name: "Post-dated cheques" })).toBeInTheDocument();
    expect(within(rail).queryByRole("link", { name: "Suppliers" })).toBeNull();
  });

  it("opens a 'coming soon' page for a feature that is planned but not built", async () => {
    window.location.hash = "#/soon/payroll";
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "Payroll and WPS" })).toBeInTheDocument();
    expect(screen.getByText(/WPS salary file/)).toBeInTheDocument();
    expect(screen.getByText(/not available yet/)).toBeInTheDocument();
  });

  it("restores a web session with the refresh cookie and shows the dashboard", async () => {
    const { api, calls } = shopApi({ signedIn: true });
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "Welcome, Fatima Owner" })).toBeInTheDocument();
    expect(screen.getAllByTestId(/^kpi-/)).toHaveLength(6);
    const refresh = calls.filter((c) => c.path === "/auth/refresh");
    expect(refresh).toHaveLength(1);
    expect(refresh[0]?.body).toEqual({ refresh_token: null });
  });

  it("restores a desktop session from the encrypted store and saves the rotated token", async () => {
    const store = desktopBridge("stored-refresh");
    const { api, calls } = shopApi({
      "POST /auth/refresh": { status: 200, body: { ...TOKEN, refresh_token: "rotated-refresh" } },
    });
    render(<App api={api} />);

    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });
    expect(calls.find((c) => c.path === "/auth/refresh")?.body).toEqual({ refresh_token: "stored-refresh" });
    expect(store.setRefreshToken).toHaveBeenCalledWith("rotated-refresh");
  });

  it("shows the login page instead of hanging when the server is unreachable", async () => {
    const { api } = shopApi({ "POST /auth/refresh": UNREACHABLE, "GET /health": UNREACHABLE });
    render(<App api={api} />);

    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
  });

  it("keeps the desktop login when the main PC is unreachable", async () => {
    const store = desktopBridge("stored-refresh");
    const { api } = shopApi({ "POST /auth/refresh": UNREACHABLE });
    render(<App api={api} />);

    await screen.findByRole("heading", { name: "Log in" });
    expect(store.clear).not.toHaveBeenCalled();
  });

  it("forgets the desktop login when the server rejects the token", async () => {
    const store = desktopBridge("revoked-refresh");
    const { api } = shopApi({
      "POST /auth/refresh": { status: 401, body: { code: "refresh_token_reused" } },
    });
    render(<App api={api} />);

    await screen.findByRole("heading", { name: "Log in" });
    expect(store.clear).toHaveBeenCalled();
  });

  it("explains a login attempt while the server is unreachable", async () => {
    const { api } = shopApi({ "POST /auth/login": UNREACHABLE });
    render(<App api={api} />);

    await userEvent.type(await screen.findByLabelText("Email"), "owner@alnoor.ae");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server.");
  });

  it("does not call the API on desktop when nothing is stored", async () => {
    desktopBridge(null);
    const { api, calls } = shopApi();
    render(<App api={api} />);

    await screen.findByRole("heading", { name: "Log in" });
    expect(calls.some((c) => c.path === "/auth/refresh")).toBe(false);
  });

  it("logs out", async () => {
    const { api, calls } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    await userEvent.click(screen.getByRole("button", { name: "Log out" }));

    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/auth/logout")).toBe(true);
  });

  it("switches business and remembers the choice", async () => {
    const { api } = shopApi({ signedIn: true, "GET /businesses": { status: 200, body: BUSINESSES } });
    render(<App api={api} />);
    await screen.findByText(/Al Noor Trading LLC/, { selector: "p" });

    await userEvent.selectOptions(screen.getByLabelText("Business"), "b2");

    expect(await screen.findByText(/Al Noor Textiles LLC/, { selector: "p" })).toBeInTheDocument();
    expect(localStorage.getItem("smartbiz.business.t1")).toBe("b2");
  });

  it("switches account when the user belongs to several", async () => {
    const me = {
      ...ME,
      memberships: [
        ...ME.memberships,
        { membership_id: "m2", tenant_id: "t2", tenant_name: "Other Co", status: "active" },
      ],
    };
    const { api, calls } = shopApi({
      signedIn: true,
      "GET /me": { status: 200, body: me },
      "POST /auth/switch-tenant": { status: 200, body: { ...TOKEN, tenant_id: "t2", membership_id: "m2" } },
    });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    await userEvent.selectOptions(await screen.findByLabelText("Account"), "t2");

    await waitFor(() => expect(calls.some((c) => c.path === "/auth/switch-tenant")).toBe(true));
    expect(calls.find((c) => c.path === "/auth/switch-tenant")?.body).toMatchObject({ tenant_id: "t2" });
  });

  it("opens the sales invoice with F8 on the desktop app", async () => {
    desktopBridge("stored");
    const { api } = shopApi({ "POST /auth/refresh": { status: 200, body: TOKEN } });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    fireEvent.keyDown(window, { key: "F8" });
    await waitFor(() => expect(window.location.hash).toBe("#/sales/new/sales_invoice"));
    expect(screen.queryByText(/arrives in Phase 1/)).not.toBeInTheDocument();

    fireEvent.keyDown(window, { key: "F9" });
    await waitFor(() => expect(window.location.hash).toBe("#/purchases/new/purchase_bill"));
    expect(screen.queryByText(/arrives in Phase 1/)).not.toBeInTheDocument();
  });

  it("leaves F-keys alone in a browser", async () => {
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    fireEvent.keyDown(window, { key: "F8" });

    expect(screen.queryByRole("heading", { name: "Sales invoice (F8)" })).not.toBeInTheDocument();
  });

  it("navigates from the feature rail to the screens", async () => {
    const { api } = shopApi({ signedIn: true, "GET /products": { status: 200, body: [] } });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });
    const rail = screen.getByRole("navigation", { name: "All features" });

    await userEvent.click(within(rail).getByRole("button", { name: /^2\s*Inventory/ }));
    await userEvent.click(within(rail).getByRole("link", { name: "Items" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument(); // built in M1.2

    await userEvent.click(within(rail).getByRole("button", { name: /^5\s*Reports & Compliance/ }));
    await userEvent.click(within(rail).getByRole("link", { name: "More reports" }));
    const accounts = await screen.findByRole("region", { name: "Accounts" }); // built in M1.11
    expect(within(accounts).getByRole("link", { name: "Balance sheet" })).toBeInTheDocument();
  });

  it("keeps people and setup in their own group, apart from the daily work", async () => {
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });
    const rail = screen.getByRole("navigation", { name: "All features" });

    await userEvent.click(within(rail).getByRole("button", { name: /^6\s*Administration/ }));
    expect(within(rail).getByRole("link", { name: "Price lists" })).toBeInTheDocument();
    expect(within(rail).getByRole("link", { name: "Who can do what" })).toBeInTheDocument();
    // This PC's settings exist only in the desktop app.
    expect(within(rail).queryByRole("link", { name: "This PC" })).toBeNull();

    await userEvent.click(within(rail).getByRole("button", { name: /^1\s*Procurement/ }));
    expect(within(rail).queryByRole("link", { name: "Price lists" })).toBeInTheDocument();
    expect(within(rail).getByRole("link", { name: "Suppliers" })).toBeInTheDocument();
  });

  it("is right-to-left in Arabic, with the rail still on the right", async () => {
    const { api } = shopApi({ signedIn: true });
    render(<App api={api} />);
    await screen.findByRole("heading", { name: "Welcome, Fatima Owner" });

    await setLanguage("ar");

    expect(await screen.findByRole("heading", { name: "مرحبًا، Fatima Owner" })).toBeInTheDocument();
    const rail = screen.getByRole("navigation", { name: "كل الميزات" });
    expect(document.documentElement).toHaveAttribute("dir", "rtl");
    // The row is laid out left to right so the rail stays on the right; each side keeps its own direction.
    expect(rail.closest("[dir='ltr']")).not.toBeNull();
    expect(screen.getByRole("main")).toHaveAttribute("dir", "rtl");
    expect(rail.parentElement).toHaveAttribute("dir", "rtl");
  });
});

describe("Translations", () => {
  it("English and Arabic have exactly the same keys", () => {
    const keys = (o: object, prefix = ""): string[] =>
      Object.entries(o).flatMap(([k, v]) =>
        v && typeof v === "object" ? keys(v as object, `${prefix}${k}.`) : [`${prefix}${k}`],
      );
    // Plural forms differ by language (English: one/other; Arabic: zero/one/two/few/many/other), so compare
    // the words without their plural endings: a missing translation still fails.
    const words = (o: object) =>
      [...new Set(keys(o).map((k) => k.replace(/_(zero|one|two|few|many|other)$/, "")))].sort();
    expect(words(ar)).toEqual(words(en));
  });

  it("every Arabic plural has all six forms", () => {
    const plurals = Object.keys(ar.catalog).filter((k) => k.startsWith("variantCount_"));
    expect(plurals.sort()).toEqual(
      ["zero", "one", "two", "few", "many", "other"].map((f) => `variantCount_${f}`).sort(),
    );
  });
});
