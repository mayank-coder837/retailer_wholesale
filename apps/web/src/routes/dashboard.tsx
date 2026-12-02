import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { ICONS } from "@/assets/icons";
import { cn } from "@/lib/utils";
import { useSession } from "@/auth/use-session";
import { money } from "@/routes/accounts/queries";
import { findFeature, featurePath } from "@/shell/features";
import { useBusiness } from "@/shell/use-business";

/** The owner's daily view from concept v2: six figures for today, read from the ledgers (P2.1). */
const KPIS = ["salesToday", "receivables", "afterPdc", "chequesDue", "cashBank", "lowStock"] as const;
type Kpi = (typeof KPIS)[number];

/** The things done most often, one click from the home page. */
const PINNED = ["newInvoice", "receipt", "purchaseBill", "payment", "items"] as const;

export function DashboardPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { tenantId } = useSession();
  const { current } = useBusiness();
  const me = useQuery({
    queryKey: ["me", tenantId],
    queryFn: async () => (await api.GET("/me")).data ?? null,
  });
  const figures = useQuery({
    queryKey: ["dashboard", tenantId, current?.id],
    enabled: !!current,
    // Someone without report access simply sees dashes, not an error page.
    queryFn: async () =>
      (await api.GET("/reports/dashboard", { params: { query: { business_id: current!.id } } })).data ?? null,
  });
  const businessName = current
    ? i18n.language === "ar"
      ? current.legal_name_ar
      : current.legal_name_en
    : "";
  const d = figures.data;
  const today = new Intl.DateTimeFormat(i18n.language, { dateStyle: "full", timeZone: "Asia/Dubai" }).format(
    new Date(),
  );

  function value(kpi: Kpi): string {
    if (!d) return "—";
    switch (kpi) {
      case "salesToday":
        return money(d.sales_today);
      case "receivables":
        return money(d.receivables);
      case "afterPdc":
        return money(d.after_pdc);
      case "chequesDue":
        return money(d.cheques_due_amount);
      case "cashBank":
        return money(d.cash_bank);
      case "lowStock":
        return String(d.low_stock_items);
    }
  }

  function note(kpi: Kpi): string | null {
    if (!d) return figures.isPending ? null : t("dashboard.unavailable");
    if (kpi === "chequesDue") return t("dashboard.chequeCount", { count: d.cheques_due_count });
    if (kpi === "lowStock") return t("dashboard.lowStockHint");
    return null;
  }

  // What needs a person, taken from the same figures: only things that are actually pending.
  const attention: { key: string; text: string; to: string; action: string }[] = [];
  if (d && d.low_stock_items > 0) {
    attention.push({
      key: "lowStock",
      text: t("dashboard.attention.lowStock", { count: d.low_stock_items }),
      to: "/inventory/stock",
      action: t("dashboard.attention.view"),
    });
  }
  if (d && d.cheques_due_count > 0) {
    attention.push({
      key: "cheques",
      text: t("dashboard.attention.cheques", { count: d.cheques_due_count }),
      to: "/accounts/cheques",
      action: t("dashboard.attention.view"),
    });
  }
  if (d && Number(d.receivables) > 0) {
    attention.push({
      key: "receivables",
      text: t("dashboard.attention.receivables"),
      to: "/accounts/ageing",
      action: t("dashboard.attention.view"),
    });
  }

  return (
    <div className="flex flex-col gap-[clamp(1rem,1.6vw,1.5rem)]">
      <section
        aria-label={t("dashboard.subtitle")}
        className="relative overflow-hidden rounded-[1.75rem] bg-brand px-[clamp(1.4rem,3vw,2.5rem)] py-[clamp(1.5rem,2.4vw,2rem)] text-brand-foreground"
      >
        <svg aria-hidden width="100%" height="100%" className="absolute inset-0">
          <defs>
            <pattern id="brand-star" width="64" height="64" patternUnits="userSpaceOnUse">
              <path
                d="M32 6l6.5 15.5L54 28l-15.5 6.5L32 50l-6.5-15.5L10 28l15.5-6.5z"
                fill="none"
                stroke="#fff"
                strokeOpacity="0.08"
                strokeWidth="1.2"
              />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#brand-star)" />
        </svg>
        <div className="relative flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <p className="text-sm text-brand-foreground/75">
              {businessName && `${businessName} · `}
              {today}
            </p>
            <h1 className="mt-1.5 font-display text-[clamp(1.75rem,1.3rem+1.4vw,2.75rem)] font-medium leading-[1.12] tracking-tight">
              {t("dashboard.welcome", { name: me.data?.user.full_name ?? "" })}
            </h1>
            <p className="mt-1 font-display text-[clamp(1.25rem,1rem+0.9vw,1.9rem)] text-[#e8c879]">
              {d ? t("dashboard.soldToday", { amount: money(d.sales_today) }) : t("dashboard.subtitle")}
            </p>
          </div>
          <Link
            to="/sales/new/$kind"
            params={{ kind: "sales_invoice" }}
            className="rounded-full bg-accent px-5 py-3 text-sm font-bold text-accent-foreground hover:bg-accent/85"
          >
            {t("features.newInvoice.title")}
          </Link>
        </div>
      </section>

      <section
        className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,11.5rem),1fr))] gap-[clamp(0.6rem,1vw,1rem)]"
        aria-label={t("dashboard.subtitle")}
      >
        {KPIS.map((kpi) => (
          <article
            key={kpi}
            className={cn(
              "rounded-[1.25rem] p-[clamp(0.9rem,1.4vw,1.2rem)]",
              // The one gold card: what the owner looks at first.
              kpi === "salesToday" ? "bg-[#e8c879] text-accent-foreground" : "border-[1.5px] bg-card",
            )}
            data-testid={`kpi-${kpi}`}
          >
            <h2
              className={cn(
                "text-xs font-semibold",
                kpi === "salesToday" ? "text-accent-foreground/75" : "text-muted-foreground",
              )}
            >
              {t(`dashboard.kpi.${kpi}`)}
            </h2>
            <p className="mt-2 text-[clamp(1.25rem,1.05rem+0.6vw,1.65rem)] font-bold tabular-nums tracking-tight">
              {value(kpi)}
            </p>
            <p
              className={cn(
                "mt-1 min-h-4 text-xs",
                kpi === "salesToday" ? "text-accent-foreground/75" : "text-muted-foreground",
              )}
            >
              {note(kpi)}
            </p>
          </article>
        ))}
      </section>

      <section aria-label={t("dashboard.pinned")}>
        <h2 className="mb-2.5 text-sm font-bold text-muted-foreground">{t("dashboard.pinned")}</h2>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,12.5rem),1fr))] gap-3">
          {PINNED.map((id) => {
            const f = findFeature(id)!;
            return (
              <Link
                key={id}
                to={featurePath(f)}
                className="flex items-center gap-3 rounded-[1.1rem] border-[1.5px] bg-card px-4 py-3.5 transition-colors hover:border-primary"
              >
                <img src={ICONS[f.icon]} alt="" width={48} height={48} className="block flex-none" />
                <span className="min-w-0 flex-1">
                  <strong className="block text-[0.95rem]">{t(`features.${id}.title`)}</strong>
                  <span className="text-xs text-muted-foreground">{t(`features.${id}.hint`)}</span>
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      <section
        aria-label={t("dashboard.attention.title")}
        className="rounded-[1.4rem] bg-brand px-[clamp(1.1rem,2vw,1.5rem)] py-5 text-brand-foreground"
      >
        <h2 className="mb-3 text-base font-bold">{t("dashboard.attention.title")}</h2>
        {attention.length === 0 ? (
          <p className="text-sm text-brand-foreground/75">{t("dashboard.attention.none")}</p>
        ) : (
          <ul className="flex flex-col gap-2.5 text-sm">
            {attention.map((n) => (
              <li
                key={n.key}
                className="flex items-center gap-3 rounded-2xl bg-white/10 px-3.5 py-3"
                data-testid={`attention-${n.key}`}
              >
                <span aria-hidden className="size-2.5 flex-none rounded-full bg-[#e8c879]" />
                <span className="min-w-0 flex-1">{n.text}</span>
                <Link to={n.to} className="font-bold text-[#e8c879] hover:underline">
                  {n.action}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
