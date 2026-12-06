import {
  createHashHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
} from "@tanstack/react-router";

import { AccountPage } from "@/routes/accounts/account";
import { AgeingPage } from "@/routes/accounts/ageing";
import { PdcPage } from "@/routes/accounts/pdc";
import { PdcEntryRoute } from "@/routes/accounts/pdc-entry";
import { PdcRegisterPage } from "@/routes/accounts/pdcs";
import { ChartPage } from "@/routes/accounts/chart";
import { PeriodsPage } from "@/routes/accounts/periods";
import { TrialBalancePage } from "@/routes/accounts/trial-balance";
import { VatReturnPage } from "@/routes/accounts/vat-return";
import { BalanceSheetPage } from "@/routes/reports/balance-sheet";
import { DayBookPage } from "@/routes/reports/day-book";
import { ProfitLossPage } from "@/routes/reports/profit-loss";
import { ReportsPage } from "@/routes/reports/reports";
import {
  OpenOrdersPage,
  PurchaseRegisterPage,
  PurchaseSummaryPage,
  SalesRegisterPage,
  SalesSummaryPage,
} from "@/routes/reports/registers";
import { VoucherPage } from "@/routes/accounts/voucher";
import { VoucherRoute } from "@/routes/accounts/voucher-entry";
import { VouchersPage } from "@/routes/accounts/vouchers";
import { CatalogSettingsPage } from "@/routes/catalog/catalog-settings";
import { NewProductPage } from "@/routes/catalog/new-product";
import { ProductPage } from "@/routes/catalog/product";
import { ProductsPage } from "@/routes/catalog/products";
import { NewPartyPage } from "@/routes/parties/new-party";
import { PartiesPage } from "@/routes/parties/parties";
import { PartyPage } from "@/routes/parties/party";
import { PricingSettingsPage } from "@/routes/pricing/pricing-settings";
import { PurchaseDocumentPage } from "@/routes/purchasing/purchase-document";
import { PurchaseEntryRoute } from "@/routes/purchasing/purchase-entry";
import { PurchasesPage } from "@/routes/purchasing/purchases";
import { SalesPrintPage } from "@/routes/sales/sales-print";
import { SalesDocumentPage } from "@/routes/sales/sales-document";
import { SalesEntryRoute } from "@/routes/sales/sales-entry";
import { SalesPage } from "@/routes/sales/sales";
import { DashboardPage } from "@/routes/dashboard";
import { ApprovalsPage } from "@/routes/approvals/approvals";
import { BankPage } from "@/routes/bank/bank";
import { CountSheetPage } from "@/routes/counting/count-sheet";
import { CostCentresPage } from "@/routes/costcentres/cost-centres";
import { SyncConflictsPage } from "@/routes/sync/conflicts";
import { StatementSheetPage } from "@/routes/accounts/statement-sheet";
import { SetupPage } from "@/routes/settings/setup";
import { StockCountsPage } from "@/routes/counting/counts";
import { ReorderPage } from "@/routes/counting/reorder";
import { BarcodeLabelsPage } from "@/routes/inventory/labels";
import { EmployeePage } from "@/routes/people/employee";
import { EmployeesPage } from "@/routes/people/employees";
import { PayrollPage } from "@/routes/people/payroll";
import { PayrollRunPage } from "@/routes/people/payroll-run";
import { TillPage } from "@/routes/pos/till";
import { RemindersPage } from "@/routes/reminders/reminders";
import { SoonPage } from "@/routes/soon";
import { IndexRedirect } from "@/routes/index-redirect";
import { StockDocumentsPage } from "@/routes/inventory/documents";
import { ItemLedgerPage } from "@/routes/inventory/item-ledger";
import { NegativeStockPage, StockPage } from "@/routes/inventory/stock";
import { StockDocumentPage } from "@/routes/inventory/stock-document";
import { StockEntryRoute } from "@/routes/inventory/stock-entry";
import { AssistantPage } from "@/routes/assistant/assistant-page";
import { ImportPage } from "@/routes/imports/import-page";
import { ReconciliationPage } from "@/routes/imports/reconciliation";
import { LoginPage } from "@/routes/login";
import { RolesPage } from "@/routes/roles";
import { SignupPage } from "@/routes/signup";
import { ThisPcPage } from "@/routes/this-pc";
import { AppShell } from "@/shell/app-shell";

const rootRoute = createRootRoute({ component: Outlet });

const indexRoute = createRoute({ getParentRoute: () => rootRoute, path: "/", component: IndexRedirect });
const loginRoute = createRoute({ getParentRoute: () => rootRoute, path: "/login", component: LoginPage });
const signupRoute = createRoute({ getParentRoute: () => rootRoute, path: "/signup", component: SignupPage });

/** Everything below needs a signed-in user; AppShell sends others to /login. */
const appRoute = createRoute({ getParentRoute: () => rootRoute, id: "app", component: AppShell });

const dashboardRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/dashboard",
  component: DashboardPage,
});
const tillRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/till",
  component: TillPage,
});
const remindersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reminders",
  component: RemindersPage,
});
const bankRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/bank",
  component: BankPage,
});
const employeesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/employees",
  component: EmployeesPage,
});
const employeeRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/employees/$employeeId",
  component: EmployeePage,
});
const payrollRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/payroll",
  component: PayrollPage,
});
const payrollRunRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/payroll/$runId",
  component: PayrollRunPage,
});
const salesRegisterRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/sales-register",
  component: SalesRegisterPage,
});
const purchaseRegisterRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/purchase-register",
  component: PurchaseRegisterPage,
});
const salesSummaryRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/sales-summary",
  component: SalesSummaryPage,
});
const purchaseSummaryRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/purchase-summary",
  component: PurchaseSummaryPage,
});
const openOrdersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/open-purchase-orders",
  component: OpenOrdersPage,
});
const statementSheetRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/statement-sheet",
  component: StatementSheetPage,
});
const setupRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings",
  component: SetupPage,
});
const costCentresRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/cost-centres",
  component: CostCentresPage,
});
const syncConflictsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sync-conflicts",
  component: SyncConflictsPage,
});
const reorderRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reorder",
  component: ReorderPage,
});
const labelsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/labels",
  component: BarcodeLabelsPage,
});
const stockCountsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock-counts",
  component: StockCountsPage,
});
const stockCountRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/stock-counts/$countId",
  component: CountSheetPage,
});
const approvalsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/approvals",
  component: ApprovalsPage,
});
const soonRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/soon/$feature",
  component: SoonPage,
});
const rolesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/roles",
  component: RolesPage,
});
const inventoryRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory",
  component: ProductsPage,
});
const newProductRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/products/new",
  component: NewProductPage,
});
const productRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/products/$productId",
  component: ProductPage,
});
const stockRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/stock",
  component: StockPage,
});
const negativeStockRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/negative",
  component: NegativeStockPage,
});
const itemLedgerRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/items/$variantId",
  component: ItemLedgerPage,
});
const stockDocumentsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/documents",
  component: StockDocumentsPage,
});
const newStockDocumentRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/documents/new/$kind",
  component: StockEntryRoute,
});
const stockDocumentRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/inventory/documents/$docId",
  component: StockDocumentPage,
});
const partiesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/parties",
  component: PartiesPage,
});
const newPartyRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/parties/new",
  component: NewPartyPage,
});
const partyRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/parties/$partyId",
  component: PartyPage,
});
const catalogSettingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/catalog",
  component: CatalogSettingsPage,
});
const assistantRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/assistant",
  component: AssistantPage,
});
const importRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/import",
  component: ImportPage,
});
const reconciliationRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/import/reconciliation",
  component: ReconciliationPage,
});
const pricingSettingsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/pricing",
  component: PricingSettingsPage,
});
const thisPcRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/settings/this-pc",
  component: ThisPcPage,
});
/** Voucher entry: the accounting vouchers (M1.5). Sales and purchases have their own screens (/sales, /purchases). */
const voucherRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/vouchers/$kind",
  component: VoucherRoute,
});
const salesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sales",
  component: SalesPage,
});
/** ``from``: start from an earlier document (a quotation to order, an order to deliver or invoice…). */
const newSalesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sales/new/$kind",
  validateSearch: (search: Record<string, unknown>): { from?: string } =>
    typeof search.from === "string" ? { from: search.from } : {},
  component: SalesEntryRoute,
});
const salesDocRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sales/$docId",
  component: SalesDocumentPage,
});
const salesPrintRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/sales/$docId/print",
  component: SalesPrintPage,
});
const purchasesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchases",
  component: PurchasesPage,
});
/** ``from``: start from an earlier document (an order to receive, a receipt to bill, a bill to return). */
const newPurchaseRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchases/new/$kind",
  validateSearch: (search: Record<string, unknown>): { from?: string } =>
    typeof search.from === "string" ? { from: search.from } : {},
  component: PurchaseEntryRoute,
});
const purchaseRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/purchases/$docId",
  component: PurchaseDocumentPage,
});
const accountsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts",
  component: ChartPage,
});
const vouchersRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/vouchers",
  component: VouchersPage,
});
const voucherViewRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/vouchers/$voucherId",
  component: VoucherPage,
});
const trialBalanceRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/trial-balance",
  component: TrialBalancePage,
});
const chequesRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/cheques",
  component: PdcRegisterPage,
});
/** ``direction``: received (the default) or issued. */
const newChequeRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/cheques/new",
  validateSearch: (search: Record<string, unknown>): { direction?: string } =>
    typeof search.direction === "string" ? { direction: search.direction } : {},
  component: PdcEntryRoute,
});
const chequeRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/cheques/$pdcId",
  component: PdcPage,
});
const reportsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports",
  component: ReportsPage,
});
const profitLossRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/profit-loss",
  component: ProfitLossPage,
});
const balanceSheetRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/balance-sheet",
  component: BalanceSheetPage,
});
const dayBookRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/reports/day-book",
  component: DayBookPage,
});
const vatReturnRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/vat-return",
  component: VatReturnPage,
});
const ageingRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/ageing",
  component: AgeingPage,
});
const periodsRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/periods",
  component: PeriodsPage,
});
const accountRoute = createRoute({
  getParentRoute: () => appRoute,
  path: "/accounts/$accountId",
  component: AccountPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  signupRoute,
  appRoute.addChildren([
    dashboardRoute,
    approvalsRoute,
    tillRoute,
    remindersRoute,
    bankRoute,
    labelsRoute,
    reorderRoute,
    costCentresRoute,
    setupRoute,
    statementSheetRoute,
    salesRegisterRoute,
    purchaseRegisterRoute,
    salesSummaryRoute,
    purchaseSummaryRoute,
    openOrdersRoute,
    syncConflictsRoute,
    employeesRoute,
    employeeRoute,
    payrollRoute,
    payrollRunRoute,
    stockCountsRoute,
    stockCountRoute,
    soonRoute,
    rolesRoute,
    thisPcRoute,
    inventoryRoute,
    newProductRoute,
    productRoute,
    stockRoute,
    negativeStockRoute,
    itemLedgerRoute,
    stockDocumentsRoute,
    newStockDocumentRoute,
    stockDocumentRoute,
    partiesRoute,
    newPartyRoute,
    partyRoute,
    catalogSettingsRoute,
    pricingSettingsRoute,
    importRoute,
    assistantRoute,
    reconciliationRoute,
    salesRoute,
    newSalesRoute,
    salesDocRoute,
    salesPrintRoute,
    purchasesRoute,
    newPurchaseRoute,
    purchaseRoute,
    voucherRoute,
    accountsRoute,
    vouchersRoute,
    voucherViewRoute,
    trialBalanceRoute,
    chequesRoute,
    newChequeRoute,
    chequeRoute,
    ageingRoute,
    vatReturnRoute,
    periodsRoute,
    accountRoute,
    reportsRoute,
    profitLossRoute,
    balanceSheetRoute,
    dayBookRoute,
  ]),
]);

/** Hash history: works the same from Electron (file://), the local API and a CDN without server rewrites. */
export function createAppRouter() {
  return createRouter({ routeTree, history: createHashHistory() });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
