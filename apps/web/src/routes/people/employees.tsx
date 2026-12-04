import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { money } from "@/routes/accounts/queries";
import { errorCode } from "@/routes/catalog/queries";
import { amount, EMPTY_FIELDS, type EmployeeFields } from "@/routes/people/employee-fields";
import { EmployeeForm } from "@/routes/people/employee-form";
import {
  useCreateEmployee,
  useEmployees,
  useExpiringDocuments,
  type ExpiringDocument,
} from "@/routes/people/queries";
import { useBusiness } from "@/shell/use-business";

/** "Expired 5 days ago", "Expires today", "Expires in 20 days". */
export function ExpiryText({ daysLeft }: { daysLeft: number }) {
  const { t } = useTranslation();
  if (daysLeft < 0) return <>{t("people.expiry.expired", { count: -daysLeft })}</>;
  if (daysLeft === 0) return <>{t("people.expiry.today")}</>;
  return <>{t("people.expiry.inDays", { count: daysLeft })}</>;
}

function ExpiringPanel({ items }: { items: ExpiringDocument[] }) {
  const { t, i18n } = useTranslation();
  if (items.length === 0) return null;
  return (
    <section
      aria-label={t("people.expiring.title")}
      className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] border-accent bg-accent-soft p-4"
    >
      <h2 className="font-display text-lg font-semibold tracking-tight">
        {t("people.expiring.title", { count: items.length })}
      </h2>
      <ul className="flex list-none flex-col gap-1 p-0 text-sm">
        {items.map((d) => (
          <li key={d.document_id} className="flex flex-wrap gap-x-3">
            <Link
              to="/employees/$employeeId"
              params={{ employeeId: d.employee_id }}
              className="font-semibold underline-offset-2 hover:underline"
            >
              {i18n.language === "ar" ? d.name_ar : d.name_en}
            </Link>
            <span>{t(`people.docTypes.${d.doc_type}`)}</span>
            <span className={cn(d.days_left < 0 && "font-bold text-destructive")}>
              <ExpiryText daysLeft={d.days_left} />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** People (C1): the staff list, who is on the books, and which papers (visa, Emirates ID…) are running out. */
export function EmployeesPage() {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const [status, setStatus] = useState<"active" | "left" | "">("active");
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const employees = useEmployees(current?.id, status, q.trim());
  const expiring = useExpiringDocuments(current?.id);
  const create = useCreateEmployee();

  function save(f: EmployeeFields) {
    if (!current) return;
    const text = (v: string) => (v.trim() === "" ? null : v.trim());
    create.mutate(
      {
        business_id: current.id,
        code: f.code.trim(),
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
      },
      { onSuccess: () => setAdding(false) },
    );
  }

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
            {t("people.title")}
          </h1>
          <p className="mt-1 text-muted-foreground">{t("people.intro")}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild>
            <Link to="/payroll">{t("people.toPayroll")}</Link>
          </Button>
          {!adding && <Button onClick={() => setAdding(true)}>{t("people.add")}</Button>}
        </div>
      </header>

      {adding && (
        <section aria-label={t("people.add")} className="flex flex-col gap-2">
          <h2 className="font-display text-xl font-semibold tracking-tight">{t("people.add")}</h2>
          <EmployeeForm
            initial={EMPTY_FIELDS}
            creating
            pending={create.isPending}
            onSubmit={save}
            onCancel={() => setAdding(false)}
            submitLabel={t("people.form.create")}
          />
          {create.isError && (
            <p role="alert" className="text-destructive">
              {t(`people.errors.${errorCode(create.error)}`, { defaultValue: t("people.errors.generic") })}
            </p>
          )}
        </section>
      )}

      <ExpiringPanel items={expiring.data ?? []} />

      <section aria-label={t("people.list")} className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("people.search")}
            <input
              type="search"
              className={cn(inputClass, "w-64")}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("people.show")}
            <select
              className={cn(inputClass, "w-44")}
              value={status}
              onChange={(e) => setStatus(e.target.value as typeof status)}
            >
              <option value="active">{t("people.status.active")}</option>
              <option value="left">{t("people.status.left")}</option>
              <option value="">{t("people.status.all")}</option>
            </select>
          </label>
        </div>
        {employees.isError && (
          <p role="alert" className="text-destructive">
            {t(`people.errors.${errorCode(employees.error)}`, { defaultValue: t("people.errors.generic") })}
          </p>
        )}
        {employees.data && employees.data.length === 0 && (
          <p className="text-muted-foreground">{t("people.empty")}</p>
        )}
        {employees.data && employees.data.length > 0 && (
          <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
            <table className="w-full min-w-[40rem] border-collapse text-sm">
              <thead>
                <tr className="bg-muted text-xs text-muted-foreground">
                  <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                    {t("people.col.employee")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                    {t("people.col.job")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                    {t("people.col.joined")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("people.col.monthly")}
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                    {t("people.col.status")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {employees.data.map((e) => (
                  <tr key={e.id} className="border-t">
                    <th scope="row" className="px-4 py-2 text-start font-semibold">
                      <Link
                        to="/employees/$employeeId"
                        params={{ employeeId: e.id }}
                        className="underline-offset-2 hover:underline"
                      >
                        {i18n.language === "ar" ? e.name_ar : e.name_en}
                      </Link>
                      <span className="block text-xs font-normal text-muted-foreground">{e.code}</span>
                    </th>
                    <td className="px-2 py-2">{e.job_title ?? "—"}</td>
                    <td className="px-2 py-2 tabular-nums">{e.join_date}</td>
                    <td className="px-2 py-2 text-end tabular-nums">
                      {money(
                        String(
                          Number(e.basic_salary) +
                            Number(e.housing_allowance) +
                            Number(e.transport_allowance) +
                            Number(e.other_allowance),
                        ),
                      )}
                    </td>
                    <td className="px-4 py-2">{t(`people.status.${e.status}`)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
