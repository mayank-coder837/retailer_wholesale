import type { IconName } from "@/assets/icons";

/**
 * The feature rail: every screen of the product, grouped by the way a trading business works (buy, stock, sell,
 * collect and pay, report, behind the scenes). A feature with a `to` opens a real screen; one without opens the
 * "coming soon" page (`/soon/<id>`) that says what it will do.
 */
export type FeatureTarget =
  | {
      to: "/sales/new/$kind" | "/purchases/new/$kind" | "/vouchers/$kind" | "/inventory/documents/new/$kind";
      kind: string;
    }
  | { to: string; kind?: undefined };

export type Feature = {
  id: string;
  icon: IconName;
  /** Where it opens; absent means not built yet. */
  target?: FeatureTarget;
  /** Desktop keyboard shortcut shown beside it. */
  key?: string;
  /** Only shown inside the desktop app (this PC's settings). */
  desktopOnly?: boolean;
};

export type FeatureGroup = { id: string; number: number; features: Feature[] };

export const FEATURE_GROUPS: FeatureGroup[] = [
  {
    id: "buy",
    number: 1,
    features: [
      { id: "suppliers", icon: "users", target: { to: "/parties" } },
      { id: "purchaseOrder", icon: "order", target: { to: "/purchases/new/$kind", kind: "purchase_order" } },
      {
        id: "purchaseBill",
        icon: "bill",
        key: "F9",
        target: { to: "/purchases/new/$kind", kind: "purchase_bill" },
      },
      { id: "purchaseReturn", icon: "back", target: { to: "/purchases/new/$kind", kind: "purchase_return" } },
      { id: "purchaseList", icon: "truck", target: { to: "/purchases" } },
      { id: "approvals", icon: "shield", target: { to: "/approvals" } },
    ],
  },
  {
    id: "stock",
    number: 2,
    features: [
      { id: "items", icon: "box", target: { to: "/inventory" } },
      { id: "stockOnHand", icon: "grid", target: { to: "/inventory/stock" } },
      {
        id: "stockAdjustment",
        icon: "adjust",
        target: { to: "/inventory/documents/new/$kind", kind: "stock_adjustment" },
      },
      {
        id: "branchTransfer",
        icon: "transfer",
        target: { to: "/inventory/documents/new/$kind", kind: "stock_transfer" },
      },
      { id: "stockCount", icon: "count", target: { to: "/stock-counts" } },
      { id: "reorder", icon: "trend", target: { to: "/reorder" } },
      { id: "barcodeLabels", icon: "barcode", target: { to: "/inventory/labels" } },
    ],
  },
  {
    id: "sell",
    number: 3,
    features: [
      {
        id: "newInvoice",
        icon: "invoice",
        key: "F8",
        target: { to: "/sales/new/$kind", kind: "sales_invoice" },
      },
      { id: "salesList", icon: "history", target: { to: "/sales" } },
      { id: "till", icon: "till", target: { to: "/till" } },
      { id: "reminders", icon: "bell", target: { to: "/reminders" } },
    ],
  },
  {
    id: "collect",
    number: 4,
    features: [
      { id: "receipt", icon: "inn", key: "F6", target: { to: "/vouchers/$kind", kind: "receipt" } },
      { id: "payment", icon: "out", key: "F5", target: { to: "/vouchers/$kind", kind: "payment" } },
      { id: "cheques", icon: "cheque", target: { to: "/accounts/cheques" } },
      { id: "journal", icon: "journal", target: { to: "/vouchers/$kind", kind: "journal" } },
      { id: "ageing", icon: "trend", target: { to: "/accounts/ageing" } },
      { id: "statementSheet", icon: "order", target: { to: "/statement-sheet" } },
      { id: "bankMatching", icon: "bank", target: { to: "/bank" } },
      { id: "costCentres", icon: "grid", target: { to: "/cost-centres" } },
    ],
  },
  {
    id: "report",
    number: 5,
    features: [
      { id: "dayBook", icon: "order", target: { to: "/reports/day-book" } },
      { id: "profitLoss", icon: "trend", target: { to: "/reports/profit-loss" } },
      { id: "balanceSheet", icon: "bars", target: { to: "/reports/balance-sheet" } },
      { id: "trialBalance", icon: "journal", target: { to: "/accounts/trial-balance" } },
      { id: "vatReturn", icon: "vat", target: { to: "/accounts/vat-return" } },
      { id: "moreReports", icon: "grid", target: { to: "/reports" } },
    ],
  },
  {
    id: "behind",
    number: 6,
    features: [
      { id: "setup", icon: "gear", target: { to: "/settings" } },
      { id: "employees", icon: "id", target: { to: "/employees" } },
      { id: "payroll", icon: "wallet", target: { to: "/payroll" } },
      { id: "roles", icon: "key", target: { to: "/settings/roles" } },
      { id: "importData", icon: "upload", target: { to: "/settings/import" } },
      { id: "syncConflicts", icon: "shield", target: { to: "/sync-conflicts" } },
      { id: "catalog", icon: "gear", target: { to: "/settings/catalog" } },
      { id: "pricing", icon: "cheque", target: { to: "/settings/pricing" } },
      { id: "assistant", icon: "bars", target: { to: "/assistant" } },
      { id: "thisPc", icon: "till", target: { to: "/settings/this-pc" }, desktopOnly: true },
    ],
  },
];

/** Every feature, flat; the "coming soon" page looks one up by id. */
export const ALL_FEATURES: Feature[] = FEATURE_GROUPS.flatMap((g) => g.features);

export function findFeature(id: string): Feature | undefined {
  return ALL_FEATURES.find((f) => f.id === id);
}

/** The path a feature opens, as a URL path (for matching the current page and for plain links). */
export function featurePath(f: Feature): string {
  if (!f.target) return `/soon/${f.id}`;
  if (f.target.kind) return f.target.to.replace("$kind", f.target.kind);
  return f.target.to;
}
