/**
 * Every setup screen of the product in the groups a trader thinks in (point of sale, selling, buying, stock,
 * accounting, people, data). The Setup page lists them; each has a title and a line of what it is for.
 */
export type SetupItem = { id: string; to: string; desktopOnly?: boolean };
export type SetupGroup = { id: string; items: SetupItem[] };

export const SETUP_GROUPS: SetupGroup[] = [
  {
    id: "pos",
    items: [
      { id: "tills", to: "/till" },
      { id: "cashiers", to: "/settings/roles" },
      { id: "labels", to: "/inventory/labels" },
    ],
  },
  {
    id: "selling",
    items: [
      { id: "customers", to: "/parties" },
      { id: "pricing", to: "/settings/pricing" },
      { id: "reminders", to: "/reminders" },
    ],
  },
  {
    id: "buying",
    items: [
      { id: "suppliers", to: "/parties" },
      { id: "approvals", to: "/approvals" },
      { id: "reorder", to: "/reorder" },
    ],
  },
  {
    id: "stock",
    items: [
      { id: "catalog", to: "/settings/catalog" },
      { id: "counts", to: "/stock-counts" },
      { id: "negative", to: "/inventory/negative" },
    ],
  },
  {
    id: "accounting",
    items: [
      { id: "chart", to: "/accounts" },
      { id: "periods", to: "/accounts/periods" },
      { id: "costCentres", to: "/cost-centres" },
      { id: "vat", to: "/accounts/vat-return" },
      { id: "bank", to: "/bank" },
    ],
  },
  {
    id: "people",
    items: [
      { id: "staff", to: "/employees" },
      { id: "payroll", to: "/payroll" },
      { id: "roles", to: "/settings/roles" },
    ],
  },
  {
    id: "data",
    items: [
      { id: "import", to: "/settings/import" },
      { id: "conflicts", to: "/sync-conflicts" },
      { id: "thisPc", to: "/settings/this-pc", desktopOnly: true },
    ],
  },
];
