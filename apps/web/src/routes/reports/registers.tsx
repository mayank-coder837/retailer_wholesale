import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { cn } from "@/lib/utils";
import { money, todayIso } from "@/routes/accounts/queries";
import { unwrap } from "@/routes/catalog/queries";
import { ExportBar } from "@/routes/reports/export-bar";
import { presetPeriod, type Period, type Preset } from "@/routes/reports/queries";
import { PeriodPicker, ReportsNav } from "@/routes/reports/report-parts";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";

export type Side = "sales" | "purchases";
type By = "party" | "item";

function usePeriod() {
  const { current } = useBusiness();
  const [preset, setPreset] = useState<Preset>("this_month");
  const [custom, setCustom] = useState<Period>({ from: "", to: "" });
  const period: Period | null =
    preset === "custom"
      ? custom.from && custom.to
        ? custom
        : null
      : presetPeriod(preset, todayIso(), current?.fiscal_year_start_month ?? 1);
  return { preset, setPreset, custom, setCustom, period };
}

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex max-w-5xl flex-col gap-5">
      <h1 className="text-[clamp(1.5rem,1.1rem+1.1vw,2.25rem)] font-medium leading-[1.4] tracking-tight">
        {title}
      </h1>
      <div className="print:hidden">
        <ReportsNav />
      </div>
      {children}
    </div>
  );
}

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {problemText(t, "reports.errors", error, "reports.errors.generic")}
    </p>
  );
}

const th = "px-2 py-2.5 text-end font-semibold";
const td = "px-2 py-2 text-end tabular-nums";

// --- the register -------------------------------------------------------------------------------------------

type Register = components["schemas"]["DocumentRegisterOut"];

function useRegister(side: Side, businessId: string | undefined, period: Period | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["register", side, businessId, period?.from, period?.to],
    enabled: !!businessId && !!period,
    queryFn: async (): Promise<Register> => {
      const query = { business_id: businessId!, from: period!.from, to: period!.to };
      return side === "sales"
        ? unwrap(await api.GET("/reports/sales-register", { params: { query } }))
        : unwrap(await api.GET("/reports/purchase-register", { params: { query } }));
    },
  });
}

/** Reports → sales or purchase register: every invoice (or bill) and return of a period with the VAT split out. */
export function RegisterPage({ side }: { side: Side }) {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const p = usePeriod();
  const query = useRegister(side, current?.id, p.period);
  const data = query.data;
  return (
    <Shell title={t(`registers.${side}.title`)}>
      <PeriodPicker preset={p.preset} custom={p.custom} onPreset={p.setPreset} onCustom={p.setCustom} />
      <p className="text-sm text-muted-foreground">{t(`registers.${side}.hint`)}</p>
      {!p.period && <p className="text-muted-foreground">{t("reports.pickDates")}</p>}
      {query.isError && <ErrorLine error={query.error} />}
      {data && current && (
        <>
          <ExportBar
            report={`${side === "sales" ? "sales" : "purchase"}-register`}
            businessId={current.id}
            from={data.date_from}
            to={data.date_to}
          />
          {data.rows.length === 0 ? (
            <p className="text-muted-foreground">{t("registers.none")}</p>
          ) : (
            <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
              <table
                className="w-full min-w-[40rem] border-collapse text-sm"
                aria-label={t(`registers.${side}.title`)}
              >
                <thead>
                  <tr className="bg-muted text-xs text-muted-foreground">
                    <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                      {t("registers.col.document")}
                    </th>
                    <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                      {t("registers.col.date")}
                    </th>
                    <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                      {t(`registers.${side}.party`)}
                    </th>
                    <th scope="col" className={th}>
                      {t("registers.col.net")}
                    </th>
                    <th scope="col" className={th}>
                      {t("registers.col.vat")}
                    </th>
                    <th scope="col" className={cn(th, "px-4")}>
                      {t("registers.col.total")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.document_id} className="border-t">
                      <th scope="row" className="px-4 py-2 text-start font-semibold">
                        <Link
                          to={side === "sales" ? "/sales/$docId" : "/purchases/$docId"}
                          params={{ docId: r.document_id }}
                          className="underline-offset-2 hover:underline"
                        >
                          {r.number}
                        </Link>
                        {r.net.startsWith("-") && (
                          <span className="ms-2 text-xs font-normal text-muted-foreground">
                            {t("registers.return")}
                          </span>
                        )}
                      </th>
                      <td className="px-2 py-2 tabular-nums">{r.doc_date}</td>
                      <td className="px-2 py-2">
                        {(i18n.language === "ar" ? r.party_name_ar : r.party_name_en) ?? "—"}
                      </td>
                      <td className={td}>{money(r.net)}</td>
                      <td className={td}>{money(r.vat)}</td>
                      <td className={cn(td, "px-4 font-semibold")}>{money(r.total)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 font-bold">
                    <th scope="row" className="px-4 py-2.5 text-start" colSpan={3}>
                      {t("registers.totalFor", { count: data.count })}
                    </th>
                    <td className={td}>{money(data.net)}</td>
                    <td className={td} data-testid="register-vat">
                      {money(data.vat)}
                    </td>
                    <td className={cn(td, "px-4")} data-testid="register-total">
                      {money(data.total)}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </>
      )}
    </Shell>
  );
}

// --- the summary --------------------------------------------------------------------------------------------

type Summary = components["schemas"]["SummaryOut"];

function useSummary(side: Side, by: By, businessId: string | undefined, period: Period | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["summary", side, by, businessId, period?.from, period?.to],
    enabled: !!businessId && !!period,
    queryFn: async (): Promise<Summary> => {
      const query = { business_id: businessId!, from: period!.from, to: period!.to, by };
      return side === "sales"
        ? unwrap(await api.GET("/reports/sales-summary", { params: { query } }))
        : unwrap(await api.GET("/reports/purchase-summary", { params: { query } }));
    },
  });
}

/** The export key of a summary, where there is one. */
function summaryExport(side: Side, by: By): string | null {
  if (side === "sales") return by === "item" ? "sales-by-item" : "sales-by-customer";
  return by === "party" ? "purchases-by-supplier" : null;
}

/** Reports → sales or purchases by customer/supplier or by item, returns taken off, biggest first. */
export function SummaryPage({ side }: { side: Side }) {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const p = usePeriod();
  const [by, setBy] = useState<By>("party");
  const query = useSummary(side, by, current?.id, p.period);
  const data = query.data;
  return (
    <Shell title={t(`summary.${side}.title`)}>
      <PeriodPicker preset={p.preset} custom={p.custom} onPreset={p.setPreset} onCustom={p.setCustom} />
      <div role="group" aria-label={t("summary.groupBy")} className="flex flex-wrap gap-1 print:hidden">
        {(["party", "item"] as const).map((k) => (
          <button
            key={k}
            type="button"
            aria-pressed={by === k}
            onClick={() => setBy(k)}
            className={cn(
              "h-10 rounded-full border px-5 text-sm font-semibold",
              by === k ? "bg-primary text-primary-foreground" : "bg-card hover:bg-muted",
            )}
          >
            {t(`summary.by.${k === "party" ? side : "item"}`)}
          </button>
        ))}
      </div>
      {!p.period && <p className="text-muted-foreground">{t("reports.pickDates")}</p>}
      {query.isError && <ErrorLine error={query.error} />}
      {data && current && (
        <>
          <ExportBar
            report={summaryExport(side, by)}
            businessId={current.id}
            from={data.date_from}
            to={data.date_to}
          />
          {data.rows.length === 0 ? (
            <p className="text-muted-foreground">{t("registers.none")}</p>
          ) : (
            <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
              <table
                className="w-full min-w-[34rem] border-collapse text-sm"
                aria-label={t(`summary.${side}.title`)}
              >
                <thead>
                  <tr className="bg-muted text-xs text-muted-foreground">
                    <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                      {t(`summary.by.${by === "party" ? side : "item"}`)}
                    </th>
                    <th scope="col" className={th}>
                      {t("summary.documents")}
                    </th>
                    {by === "item" && (
                      <th scope="col" className={th}>
                        {t("summary.qty")}
                      </th>
                    )}
                    <th scope="col" className={th}>
                      {t("registers.col.net")}
                    </th>
                    <th scope="col" className={cn(th, "px-4")}>
                      {t("registers.col.total")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.key ?? "none"} className="border-t">
                      <th scope="row" className="px-4 py-2 text-start font-semibold">
                        {(i18n.language === "ar" ? r.name_ar : r.name_en) || "—"}
                        {r.sku && (
                          <span className="block text-xs font-normal text-muted-foreground">{r.sku}</span>
                        )}
                      </th>
                      <td className={td}>{r.documents}</td>
                      {by === "item" && <td className={td}>{Number(r.qty_base ?? 0)}</td>}
                      <td className={td}>{money(r.net)}</td>
                      <td className={cn(td, "px-4 font-semibold")}>{money(r.total)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 font-bold">
                    <th scope="row" className="px-4 py-2.5 text-start" colSpan={by === "item" ? 3 : 2}>
                      {t("summary.total")}
                    </th>
                    <td className={td} data-testid="summary-net">
                      {money(data.net)}
                    </td>
                    <td className={cn(td, "px-4")}>{money(data.total)}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </>
      )}
    </Shell>
  );
}

// --- orders still to receive ---------------------------------------------------------------------------------

/** Reports → purchase orders with goods still to receive. */
export function OpenOrdersPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { current } = useBusiness();
  const query = useQuery({
    queryKey: ["open-purchase-orders", current?.id],
    enabled: !!current,
    queryFn: async () =>
      unwrap(
        await api.GET("/reports/open-purchase-orders", { params: { query: { business_id: current!.id } } }),
      ),
  });
  const orders = query.data?.orders ?? [];
  return (
    <Shell title={t("openOrders.title")}>
      <p className="text-sm text-muted-foreground">{t("openOrders.hint")}</p>
      {query.isError && <ErrorLine error={query.error} />}
      {current && <ExportBar report="open-purchase-orders" businessId={current.id} />}
      {query.data && orders.length === 0 && <p className="text-muted-foreground">{t("openOrders.none")}</p>}
      {orders.length > 0 && (
        <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
          <table className="w-full min-w-[36rem] border-collapse text-sm" aria-label={t("openOrders.title")}>
            <thead>
              <tr className="bg-muted text-xs text-muted-foreground">
                <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                  {t("openOrders.order")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                  {t("registers.purchases.party")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                  {t("openOrders.status")}
                </th>
                <th scope="col" className={th}>
                  {t("openOrders.ordered")}
                </th>
                <th scope="col" className={cn(th, "px-4")}>
                  {t("openOrders.left")}
                </th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.document_id} className="border-t">
                  <th scope="row" className="px-4 py-2 text-start font-semibold">
                    <Link
                      to="/purchases/$docId"
                      params={{ docId: o.document_id }}
                      className="underline-offset-2 hover:underline"
                    >
                      {o.number}
                    </Link>
                    <span className="block text-xs font-normal text-muted-foreground">{o.doc_date}</span>
                  </th>
                  <td className="px-2 py-2">
                    {(i18n.language === "ar" ? o.party_name_ar : o.party_name_en) ?? "—"}
                  </td>
                  <td className="px-2 py-2">{t(`openOrders.state.${o.status}`)}</td>
                  <td className={td}>{Number(o.ordered_qty)}</td>
                  <td className={cn(td, "px-4 font-semibold")}>{Number(o.open_qty)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Shell>
  );
}

export const SalesRegisterPage = () => <RegisterPage side="sales" />;
export const PurchaseRegisterPage = () => <RegisterPage side="purchases" />;
export const SalesSummaryPage = () => <SummaryPage side="sales" />;
export const PurchaseSummaryPage = () => <SummaryPage side="purchases" />;
