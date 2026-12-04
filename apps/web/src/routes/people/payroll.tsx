import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money, useBranches } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { monthName } from "@/routes/people/month";
import { useCreateRun, usePayrollRuns, usePayrollSettings, usePutSettings } from "@/routes/people/queries";
import { useBusiness } from "@/shell/use-business";

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`payroll.errors.${errorCode(error)}`, { defaultValue: t("payroll.errors.generic") })}
    </p>
  );
}

function NewRun({ businessId }: { businessId: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const branches = useBranches(businessId);
  const create = useCreateRun();
  const now = new Date();
  const [year, setYear] = useState(String(now.getFullYear()));
  const [month, setMonth] = useState(String(now.getMonth() + 1));
  const [branchId, setBranchId] = useState("");
  const branch = branchId || branches.data?.[0]?.id || "";
  const { i18n } = useTranslation();

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!branch) return;
    create.mutate(
      { business_id: businessId, branch_id: branch, year: Number(year), month: Number(month) },
      { onSuccess: (run) => void navigate({ to: "/payroll/$runId", params: { runId: run.id } }) },
    );
  }

  return (
    <section aria-label={t("payroll.new.title")} className="flex flex-col gap-2">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("payroll.new.title")}</h2>
      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("payroll.new.month")}
          <select className={cn(inputClass, "w-44")} value={month} onChange={(e) => setMonth(e.target.value)}>
            {Array.from({ length: 12 }, (_, i) => (
              <option key={i} value={i + 1}>
                {monthName(i18n.language, 2026, i + 1).split(" ")[0]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("payroll.new.year")}
          <input
            inputMode="numeric"
            className={cn(inputClass, "w-28 tabular-nums")}
            value={year}
            onChange={(e) => setYear(e.target.value)}
          />
        </label>
        {(branches.data?.length ?? 0) > 1 && (
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("payroll.new.branch")}
            <select
              className={cn(inputClass, "w-52")}
              value={branch}
              onChange={(e) => setBranchId(e.target.value)}
            >
              {branches.data?.map((b) => (
                <option key={b.id} value={b.id}>
                  {i18n.language === "ar" ? b.name_ar : b.name_en}
                </option>
              ))}
            </select>
          </label>
        )}
        <Button type="submit" disabled={create.isPending || !branch || !/^\d{4}$/.test(year)}>
          {t("payroll.new.make")}
        </Button>
        {create.isError && <ErrorLine error={create.error} />}
      </form>
      <p className="text-xs text-muted-foreground">{t("payroll.new.hint")}</p>
    </section>
  );
}

function Settings({ businessId }: { businessId: string }) {
  const { t } = useTranslation();
  const settings = usePayrollSettings(businessId);
  const put = usePutSettings(businessId);
  const [employer, setEmployer] = useState<string | null>(null);
  const [routing, setRouting] = useState<string | null>(null);
  const employerValue = employer ?? settings.data?.employer_id ?? "";
  const routingValue = routing ?? settings.data?.employer_routing_code ?? "";
  const valid = /^\d*$/.test(employerValue) && /^\d*$/.test(routingValue);
  return (
    <details className="rounded-[1.25rem] border-[1.5px] bg-card p-4">
      <summary className="cursor-pointer font-display text-lg font-semibold tracking-tight">
        {t("payroll.settings.title")}
      </summary>
      <p className="mt-2 text-sm text-muted-foreground">{t("payroll.settings.hint")}</p>
      <form
        className="mt-3 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          put.mutate({
            employer_id: employerValue.trim() || null,
            employer_routing_code: routingValue.trim() || null,
          });
        }}
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("payroll.settings.employerId")}
          <input
            className={cn(inputClass, "w-60")}
            dir="ltr"
            value={employerValue}
            aria-invalid={!/^\d*$/.test(employerValue) || undefined}
            onChange={(e) => setEmployer(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("payroll.settings.routing")}
          <input
            className={cn(inputClass, "w-60")}
            dir="ltr"
            value={routingValue}
            aria-invalid={!/^\d*$/.test(routingValue) || undefined}
            onChange={(e) => setRouting(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={!valid || put.isPending}>
          {t("payroll.settings.save")}
        </Button>
        {put.isSuccess && (
          <span role="status" className="text-sm text-muted-foreground">
            {t("payroll.settings.saved")}
          </span>
        )}
        {put.isError && <ErrorLine error={put.error} />}
      </form>
    </details>
  );
}

/** Payroll (C3): one run a month. Make a draft, check each person's pay, post it, pay it, send the bank file. */
export function PayrollPage() {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const runs = usePayrollRuns(current?.id);
  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
            {t("payroll.title")}
          </h1>
          <p className="mt-1 text-muted-foreground">{t("payroll.intro")}</p>
        </div>
        <Button variant="outline" asChild>
          <Link to="/employees">{t("payroll.toStaff")}</Link>
        </Button>
      </header>

      {current && <NewRun businessId={current.id} />}

      <section aria-label={t("payroll.runs")} className="flex flex-col gap-2">
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("payroll.runs")}</h2>
        {runs.isError && <ErrorLine error={runs.error} />}
        {runs.data && runs.data.length === 0 && <p className="text-muted-foreground">{t("payroll.none")}</p>}
        {runs.data && runs.data.length > 0 && (
          <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
            <table className="w-full min-w-[32rem] border-collapse text-sm">
              <thead>
                <tr className="bg-muted text-xs text-muted-foreground">
                  <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                    {t("payroll.col.month")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                    {t("payroll.col.status")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("payroll.col.gross")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-end font-semibold">
                    {t("payroll.col.net")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {runs.data.map((r) => (
                  <tr key={r.id} className="border-t">
                    <th scope="row" className="px-4 py-2 text-start font-semibold">
                      <Link
                        to="/payroll/$runId"
                        params={{ runId: r.id }}
                        className="underline-offset-2 hover:underline"
                      >
                        {monthName(i18n.language, r.year, r.month)}
                      </Link>
                    </th>
                    <td className="px-2 py-2">{t(`payroll.status.${r.status}`)}</td>
                    <td className="px-2 py-2 text-end tabular-nums">{money(r.total_gross)}</td>
                    <td className="px-4 py-2 text-end font-semibold tabular-nums">{money(r.total_net)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {current && <Settings businessId={current.id} />}
    </div>
  );
}
