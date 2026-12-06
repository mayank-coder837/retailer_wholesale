import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@smartbiz/api-client";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money, todayIso } from "@/routes/accounts/queries";
import { unwrap } from "@/routes/catalog/queries";
import { presetPeriod, type Period, type Preset } from "@/routes/reports/queries";
import { PeriodPicker } from "@/routes/reports/report-parts";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";

type CostCentre = components["schemas"]["CostCentreOut"];

function useCentres(businessId: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: ["cost-centres", businessId],
    enabled: !!businessId,
    queryFn: async () =>
      unwrap(
        await api.GET("/cost-centres", {
          params: { query: { business_id: businessId!, include_archived: true } },
        }),
      ),
  });
}

function useCreateCentre() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: components["schemas"]["CostCentreIn"]) =>
      unwrap(await api.POST("/cost-centres", { body })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["cost-centres"] }),
  });
}

function useArchiveCentre() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (v: { id: string; archived: boolean }) =>
      unwrap(
        await api.PATCH("/cost-centres/{cost_centre_id}", {
          params: { path: { cost_centre_id: v.id } },
          body: { archived: v.archived },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["cost-centres"] }),
  });
}

function useProfitByCentre(businessId: string | undefined, period: Period | null) {
  const api = useApi();
  return useQuery({
    queryKey: ["profit-by-cost-centre", businessId, period?.from, period?.to],
    enabled: !!businessId && !!period,
    queryFn: async () =>
      unwrap(
        await api.GET("/reports/profit-by-cost-centre", {
          params: { query: { business_id: businessId!, from: period!.from, to: period!.to } },
        }),
      ),
  });
}

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {problemText(t, "costCentres.errors", error, "costCentres.errors.generic")}
    </p>
  );
}

function Manage({ businessId, centres }: { businessId: string; centres: CostCentre[] }) {
  const { t, i18n } = useTranslation();
  const create = useCreateCentre();
  const archive = useArchiveCentre();
  const [code, setCode] = useState("");
  const [nameEn, setNameEn] = useState("");
  const [nameAr, setNameAr] = useState("");
  const ok = /^[A-Za-z0-9._-]{1,20}$/.test(code) && nameEn.trim() !== "" && nameAr.trim() !== "";

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!ok) return;
    create.mutate(
      { business_id: businessId, code: code.trim(), name_en: nameEn.trim(), name_ar: nameAr.trim() },
      {
        onSuccess: () => {
          setCode("");
          setNameEn("");
          setNameAr("");
        },
      },
    );
  }

  return (
    <section aria-label={t("costCentres.list")} className="flex flex-col gap-3">
      {centres.length === 0 ? (
        <p className="text-muted-foreground">{t("costCentres.none")}</p>
      ) : (
        <ul className="flex list-none flex-col divide-y rounded-[1.25rem] border-[1.5px] bg-card p-0">
          {centres.map((c) => {
            const name = i18n.language === "ar" ? c.name_ar : c.name_en;
            return (
              <li
                key={c.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm"
              >
                <span className={cn("font-semibold", c.archived_at && "text-muted-foreground line-through")}>
                  <span className="me-2 font-mono text-xs text-muted-foreground" dir="ltr">
                    {c.code}
                  </span>
                  {name}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={archive.isPending}
                  aria-label={t(c.archived_at ? "costCentres.restoreFor" : "costCentres.archiveFor", {
                    name,
                  })}
                  onClick={() => archive.mutate({ id: c.id, archived: !c.archived_at })}
                >
                  {t(c.archived_at ? "costCentres.restore" : "costCentres.archive")}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("costCentres.code")}
          <input
            className={cn(inputClass, "w-28")}
            dir="ltr"
            value={code}
            aria-invalid={(code !== "" && !/^[A-Za-z0-9._-]{1,20}$/.test(code)) || undefined}
            onChange={(e) => setCode(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("costCentres.nameEn")}
          <input
            className={cn(inputClass, "w-56")}
            dir="ltr"
            value={nameEn}
            onChange={(e) => setNameEn(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("costCentres.nameAr")}
          <input
            className={cn(inputClass, "w-56")}
            dir="rtl"
            value={nameAr}
            onChange={(e) => setNameAr(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={!ok || create.isPending}>
          {t("costCentres.add")}
        </Button>
        {create.isError && <ErrorLine error={create.error} />}
        {archive.isError && <ErrorLine error={archive.error} />}
      </form>
    </section>
  );
}

function ProfitReport({ businessId, startMonth }: { businessId: string; startMonth: number }) {
  const { t, i18n } = useTranslation();
  const [preset, setPreset] = useState<Preset>("this_month");
  const [custom, setCustom] = useState<Period>({ from: "", to: "" });
  const period: Period | null =
    preset === "custom"
      ? custom.from && custom.to
        ? custom
        : null
      : presetPeriod(preset, todayIso(), startMonth);
  const report = useProfitByCentre(businessId, period);
  const data = report.data;
  return (
    <section aria-label={t("costCentres.profit.title")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("costCentres.profit.title")}</h2>
        <p className="text-sm text-muted-foreground">{t("costCentres.profit.hint")}</p>
      </div>
      <PeriodPicker preset={preset} custom={custom} onPreset={setPreset} onCustom={setCustom} />
      {report.isError && <ErrorLine error={report.error} />}
      {data && (
        <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
          <table className="w-full min-w-[40rem] border-collapse text-sm">
            <thead>
              <tr className="bg-muted text-xs text-muted-foreground">
                <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                  {t("costCentres.profit.centre")}
                </th>
                {(["sales", "costOfGoods", "otherIncome", "expenses", "net"] as const).map((k) => (
                  <th key={k} scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t(`costCentres.profit.${k}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.centres.map((c) => (
                <tr key={c.cost_centre_id ?? "none"} className="border-t">
                  <th scope="row" className="px-4 py-2 text-start font-semibold">
                    {c.cost_centre_id === null
                      ? t("costCentres.profit.untagged")
                      : i18n.language === "ar"
                        ? c.name_ar
                        : c.name_en}
                  </th>
                  <td className="px-2 py-2 text-end tabular-nums">{money(c.sales)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{money(c.cost_of_goods_sold)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{money(c.other_income)}</td>
                  <td className="px-2 py-2 text-end tabular-nums">{money(c.expenses)}</td>
                  <td className="px-2 py-2 text-end font-semibold tabular-nums">{money(c.net_profit)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t-2 font-bold">
                <th scope="row" className="px-4 py-2.5 text-start" colSpan={5}>
                  {t("costCentres.profit.total")}
                </th>
                <td className="px-2 py-2.5 text-end tabular-nums" data-testid="centres-total">
                  {money(data.net_profit)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  );
}

/** Cost centres (B8): the labels a document can carry (a shop, a project, a route) and profit read by them. */
export function CostCentresPage() {
  const { t } = useTranslation();
  const { current } = useBusiness();
  const centres = useCentres(current?.id);
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("costCentres.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("costCentres.intro")}</p>
      </header>
      {centres.isError && <ErrorLine error={centres.error} />}
      {current && centres.data && <Manage businessId={current.id} centres={centres.data} />}
      {current && <ProfitReport businessId={current.id} startMonth={current.fiscal_year_start_month} />}
    </div>
  );
}
