import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

/**
 * The launcher: the six working areas of the business with the screens in each, one click from the home page
 * (B1 of the Phase 2B plan, after the menu layout the founder's reference product uses). Only screens that exist
 * are listed; new screens are added here as they land.
 */
const AREAS = [
  {
    key: "inventory",
    links: [
      { to: "/inventory", key: "items" },
      { to: "/inventory/stock", key: "stock" },
      { to: "/inventory/documents", key: "documents" },
      { to: "/inventory/negative", key: "negative" },
    ],
  },
  {
    key: "purchasing",
    links: [
      { to: "/purchases", key: "bills" },
      { to: "/parties", key: "parties" },
      { to: "/accounts/ageing", key: "ageing" },
    ],
  },
  {
    key: "sales",
    links: [
      { to: "/sales", key: "invoices" },
      { to: "/parties", key: "customers" },
      { to: "/settings/pricing", key: "pricing" },
    ],
  },
  {
    key: "accounts",
    links: [
      { to: "/accounts/vouchers", key: "vouchers" },
      { to: "/accounts/cheques", key: "cheques" },
      { to: "/accounts/trial-balance", key: "trialBalance" },
      { to: "/accounts/periods", key: "periods" },
    ],
  },
  {
    key: "reports",
    links: [
      { to: "/reports/profit-loss", key: "profitLoss" },
      { to: "/reports/balance-sheet", key: "balanceSheet" },
      { to: "/reports/day-book", key: "dayBook" },
      { to: "/accounts/vat-return", key: "vat" },
    ],
  },
  {
    key: "setup",
    links: [
      { to: "/settings/catalog", key: "catalog" },
      { to: "/settings/import", key: "import" },
      { to: "/settings/roles", key: "roles" },
    ],
  },
] as const;

export function Launcher() {
  const { t } = useTranslation();
  return (
    <section aria-label={t("launcher.title")} className="flex flex-col gap-3">
      <h2 className="text-lg font-medium">{t("launcher.title")}</h2>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,15rem),1fr))] gap-[clamp(0.75rem,1.2vw,1.5rem)]">
        {AREAS.map((area) => (
          <nav
            key={area.key}
            aria-label={t(`launcher.area.${area.key}`)}
            className="flex flex-col gap-2 rounded-lg bg-card p-[clamp(1rem,1.5vw,1.5rem)]"
            data-testid={`launcher-${area.key}`}
          >
            <h3 className="px-1 font-semibold">{t(`launcher.area.${area.key}`)}</h3>
            <span aria-hidden className="mb-1 block h-[3px] w-6 rounded-full bg-accent" />
            {area.links.map((link) => (
              <Link
                key={`${area.key}-${link.key}`}
                to={link.to}
                className="rounded-full bg-muted px-4 py-2 text-sm font-medium transition-colors hover:bg-accent-soft hover:text-accent-foreground"
              >
                {t(`launcher.link.${link.key}`)}
              </Link>
            ))}
          </nav>
        ))}
      </div>
    </section>
  );
}
