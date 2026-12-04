import { Link, useParams } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { amount, type EmployeeFields } from "@/routes/people/employee-fields";
import { EmployeeForm } from "@/routes/people/employee-form";
import { ExpiryText } from "@/routes/people/employees";
import {
  useAddDocument,
  useDeleteDocument,
  useEmployee,
  useGratuity,
  useUpdateEmployee,
  type EmployeeDetail,
} from "@/routes/people/queries";

const DOC_TYPES = [
  "passport",
  "residence_visa",
  "emirates_id",
  "labour_card",
  "health_insurance",
  "driving_licence",
  "other",
] as const;

type DocType = (typeof DOC_TYPES)[number];

function ErrorLine({ error }: { error: unknown }) {
  const { t } = useTranslation();
  return (
    <p role="alert" className="text-destructive">
      {t(`people.errors.${errorCode(error)}`, { defaultValue: t("people.errors.generic") })}
    </p>
  );
}

function fieldsOf(e: EmployeeDetail): EmployeeFields {
  const trim = (v: string) => (v.includes(".") ? v.replace(/\.?0+$/, "") : v);
  return {
    code: e.code,
    nameEn: e.name_en,
    nameAr: e.name_ar,
    jobTitle: e.job_title ?? "",
    department: e.department ?? "",
    nationality: e.nationality ?? "",
    phone: e.phone ?? "",
    email: e.email ?? "",
    joinDate: e.join_date,
    basic: trim(e.basic_salary),
    housing: trim(e.housing_allowance),
    transport: trim(e.transport_allowance),
    other: trim(e.other_allowance),
    personCode: e.person_code ?? "",
    routingCode: e.bank_routing_code ?? "",
    iban: e.iban ?? "",
  };
}

function Documents({ employee }: { employee: EmployeeDetail }) {
  const { t } = useTranslation();
  const add = useAddDocument(employee.id);
  const remove = useDeleteDocument(employee.id);
  const [type, setType] = useState<DocType>("residence_visa");
  const [number, setNumber] = useState("");
  const [issued, setIssued] = useState("");
  const [expires, setExpires] = useState("");
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Dubai" });

  function submit(e: FormEvent) {
    e.preventDefault();
    add.mutate(
      {
        doc_type: type,
        number: number.trim() || null,
        issue_date: issued || null,
        expiry_date: expires || null,
      },
      {
        onSuccess: () => {
          setNumber("");
          setIssued("");
          setExpires("");
        },
      },
    );
  }

  return (
    <section aria-label={t("people.docs.title")} className="flex flex-col gap-3">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("people.docs.title")}</h2>
      {employee.documents.length === 0 ? (
        <p className="text-muted-foreground">{t("people.docs.none")}</p>
      ) : (
        <ul className="flex list-none flex-col divide-y rounded-[1.25rem] border-[1.5px] bg-card p-0">
          {employee.documents.map((d) => {
            const daysLeft = d.expiry_date
              ? Math.round((Date.parse(d.expiry_date) - Date.parse(today)) / 86_400_000)
              : null;
            return (
              <li
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm"
              >
                <span className="font-semibold">{t(`people.docTypes.${d.doc_type}`)}</span>
                <span dir="ltr" className="font-mono">
                  {d.number ?? "—"}
                </span>
                <span className={cn(daysLeft !== null && daysLeft < 0 && "font-bold text-destructive")}>
                  {d.expiry_date ? (
                    <>
                      {d.expiry_date} · <ExpiryText daysLeft={daysLeft ?? 0} />
                    </>
                  ) : (
                    t("people.docs.noExpiry")
                  )}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={remove.isPending}
                  aria-label={t("people.docs.removeFor", { type: t(`people.docTypes.${d.doc_type}`) })}
                  onClick={() => remove.mutate(d.id)}
                >
                  {t("people.docs.remove")}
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
          {t("people.docs.type")}
          <select
            className={cn(inputClass, "w-48")}
            value={type}
            onChange={(e) => setType(e.target.value as DocType)}
          >
            {DOC_TYPES.map((d) => (
              <option key={d} value={d}>
                {t(`people.docTypes.${d}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("people.docs.number")}
          <input
            className={cn(inputClass, "w-44")}
            dir="ltr"
            value={number}
            onChange={(e) => setNumber(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("people.docs.issued")}
          <input
            type="date"
            className={cn(inputClass, "w-44")}
            value={issued}
            onChange={(e) => setIssued(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("people.docs.expires")}
          <input
            type="date"
            className={cn(inputClass, "w-44")}
            value={expires}
            onChange={(e) => setExpires(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={add.isPending}>
          {t("people.docs.add")}
        </Button>
        {add.isError && <ErrorLine error={add.error} />}
      </form>
    </section>
  );
}

function GratuityPanel({ employee }: { employee: EmployeeDetail }) {
  const { t } = useTranslation();
  const [asOf, setAsOf] = useState("");
  const gratuity = useGratuity(employee.id, asOf);
  const g = gratuity.data;
  return (
    <section aria-label={t("people.gratuity.title")} className="flex flex-col gap-3">
      <div>
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("people.gratuity.title")}</h2>
        <p className="text-sm text-muted-foreground">{t("people.gratuity.hint")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-4 rounded-[1.25rem] border-[1.5px] bg-card p-4">
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("people.gratuity.asOf")}
          <input
            type="date"
            className={cn(inputClass, "w-44")}
            value={asOf}
            onChange={(e) => setAsOf(e.target.value)}
          />
        </label>
        {g && (
          <dl className="grid grid-cols-[auto_auto] gap-x-6 gap-y-1 text-sm" data-testid="gratuity">
            <dt className="text-muted-foreground">{t("people.gratuity.service")}</dt>
            <dd className="tabular-nums">{Number(g.service_years).toFixed(2)}</dd>
            <dt className="text-muted-foreground">{t("people.gratuity.days")}</dt>
            <dd className="tabular-nums">{Number(g.days_entitled)}</dd>
            <dt className="font-bold">{t("people.gratuity.amount")}</dt>
            <dd className="font-bold tabular-nums">AED {money(g.amount)}</dd>
          </dl>
        )}
      </div>
      {g && !g.eligible && <p className="text-sm text-muted-foreground">{t("people.gratuity.notYet")}</p>}
      {g?.capped && <p className="text-sm text-muted-foreground">{t("people.gratuity.capped")}</p>}
    </section>
  );
}

function Leaving({ employee }: { employee: EmployeeDetail }) {
  const { t } = useTranslation();
  const update = useUpdateEmployee(employee.id);
  const [end, setEnd] = useState("");
  return (
    <section aria-label={t("people.leaving.title")} className="flex flex-col gap-2">
      <h2 className="font-display text-xl font-semibold tracking-tight">{t("people.leaving.title")}</h2>
      {employee.status === "left" ? (
        <div className="flex flex-wrap items-center gap-3">
          <p>{t("people.leaving.left", { date: employee.end_date ?? "" })}</p>
          <Button variant="outline" onClick={() => update.mutate({ clear_end_date: true })}>
            {t("people.leaving.bringBack")}
          </Button>
        </div>
      ) : (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (end) update.mutate({ end_date: end, clear_end_date: false });
          }}
        >
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("people.leaving.lastDay")}
            <input
              type="date"
              className={cn(inputClass, "w-44")}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <Button type="submit" variant="outline" disabled={!end || update.isPending}>
            {t("people.leaving.mark")}
          </Button>
        </form>
      )}
      {update.isError && <ErrorLine error={update.error} />}
    </section>
  );
}

/** One employee: details and pay, papers with expiry dates, gratuity if they left today, and leaving. */
export function EmployeePage() {
  const { t, i18n } = useTranslation();
  const { employeeId } = useParams({ strict: false }) as { employeeId: string };
  const query = useEmployee(employeeId);
  const update = useUpdateEmployee(employeeId);
  const e = query.data;

  function save(f: EmployeeFields) {
    const text = (v: string) => (v.trim() === "" ? undefined : v.trim());
    update.mutate({
      clear_end_date: false,
      name_en: f.nameEn.trim(),
      name_ar: f.nameAr.trim(),
      job_title: text(f.jobTitle),
      department: text(f.department),
      nationality: text(f.nationality),
      phone: text(f.phone),
      email: text(f.email),
      join_date: f.joinDate,
      basic_salary: amount(f.basic) ?? "0",
      housing_allowance: amount(f.housing) ?? "0",
      transport_allowance: amount(f.transport) ?? "0",
      other_allowance: amount(f.other) ?? "0",
      person_code: text(f.personCode),
      bank_routing_code: text(f.routingCode),
      iban: text(f.iban.replace(/\s/g, "")),
    });
  }

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <Link to="/employees" className="text-sm text-muted-foreground underline-offset-2 hover:underline">
        ← {t("people.title")}
      </Link>
      {query.isError && <ErrorLine error={query.error} />}
      {e && (
        <>
          <header>
            <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
              {i18n.language === "ar" ? e.name_ar : e.name_en}
            </h1>
            <p className="mt-1 text-muted-foreground">
              {e.code} · {t(`people.status.${e.status}`)} · {t("people.monthlyTotal")}{" "}
              <strong className="tabular-nums">AED {money(e.monthly_total)}</strong>
            </p>
          </header>
          <section aria-label={t("people.details")} className="flex flex-col gap-2">
            <h2 className="font-display text-xl font-semibold tracking-tight">{t("people.details")}</h2>
            <EmployeeForm
              key={JSON.stringify(e)}
              initial={fieldsOf(e)}
              creating={false}
              pending={update.isPending}
              onSubmit={save}
              submitLabel={t("people.form.save")}
            />
            {update.isError && <ErrorLine error={update.error} />}
            {update.isSuccess && (
              <p role="status" className="text-sm text-muted-foreground">
                {t("people.form.saved")}
              </p>
            )}
          </section>
          <Documents employee={e} />
          <GratuityPanel employee={e} />
          <Leaving employee={e} />
        </>
      )}
    </div>
  );
}
