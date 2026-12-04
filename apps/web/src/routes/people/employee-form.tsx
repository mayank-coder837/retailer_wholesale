import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { amount, fieldsValid, MONEY_KEYS, type EmployeeFields } from "@/routes/people/employee-fields";

function Text({
  label,
  value,
  onChange,
  type = "text",
  wide,
  invalid,
  dir,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  wide?: boolean;
  invalid?: boolean;
  dir?: "ltr" | "rtl";
}) {
  return (
    <label className={cn("flex flex-col gap-1 text-sm font-medium", wide && "sm:col-span-2")}>
      {label}
      <input
        type={type}
        className={inputClass}
        value={value}
        dir={dir}
        aria-invalid={invalid || undefined}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

/** One form for adding an employee and for changing one: who they are, what they are paid, how they are paid. */
export function EmployeeForm({
  initial,
  creating,
  pending,
  onSubmit,
  onCancel,
  submitLabel,
}: {
  initial: EmployeeFields;
  creating: boolean;
  pending: boolean;
  onSubmit: (fields: EmployeeFields) => void;
  onCancel?: () => void;
  submitLabel: string;
}) {
  const { t } = useTranslation();
  const [f, setF] = useState(initial);
  const set = (key: keyof EmployeeFields) => (value: string) => setF((cur) => ({ ...cur, [key]: value }));
  const ok = fieldsValid(f, creating);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (ok) onSubmit(f);
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-5 rounded-[1.25rem] border-[1.5px] bg-card p-4 sm:p-5"
    >
      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="mb-1 text-sm font-semibold text-muted-foreground">{t("people.form.who")}</legend>
        {creating && <Text label={t("people.form.code")} value={f.code} onChange={set("code")} dir="ltr" />}
        <Text label={t("people.form.nameEn")} value={f.nameEn} onChange={set("nameEn")} dir="ltr" />
        <Text label={t("people.form.nameAr")} value={f.nameAr} onChange={set("nameAr")} dir="rtl" />
        <Text label={t("people.form.jobTitle")} value={f.jobTitle} onChange={set("jobTitle")} />
        <Text label={t("people.form.department")} value={f.department} onChange={set("department")} />
        <Text label={t("people.form.nationality")} value={f.nationality} onChange={set("nationality")} />
        <Text label={t("people.form.joinDate")} value={f.joinDate} onChange={set("joinDate")} type="date" />
        <Text label={t("people.form.phone")} value={f.phone} onChange={set("phone")} dir="ltr" />
        <Text label={t("people.form.email")} value={f.email} onChange={set("email")} type="email" dir="ltr" />
      </fieldset>
      <fieldset className="grid gap-3 sm:grid-cols-4">
        <legend className="mb-1 text-sm font-semibold text-muted-foreground">{t("people.form.pay")}</legend>
        {MONEY_KEYS.map((k) => (
          <Text
            key={k}
            label={t(`people.form.${k}`)}
            value={f[k]}
            onChange={set(k)}
            invalid={amount(f[k]) === null}
            dir="ltr"
          />
        ))}
      </fieldset>
      <fieldset className="grid gap-3 sm:grid-cols-3">
        <legend className="mb-1 text-sm font-semibold text-muted-foreground">{t("people.form.bank")}</legend>
        <Text
          label={t("people.form.personCode")}
          value={f.personCode}
          onChange={set("personCode")}
          dir="ltr"
        />
        <Text
          label={t("people.form.routingCode")}
          value={f.routingCode}
          onChange={set("routingCode")}
          dir="ltr"
        />
        <Text label={t("people.form.iban")} value={f.iban} onChange={set("iban")} dir="ltr" />
      </fieldset>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!ok || pending}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            {t("people.form.cancel")}
          </Button>
        )}
      </div>
    </form>
  );
}
