import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { errorCode } from "@/routes/catalog/queries";
import { StatementSheetGrid } from "@/routes/accounts/statement-sheet-grid";
import {
  DEFAULT_COLUMNS,
  SHEET_COLUMNS,
  downloadSheet,
  useStatementSheet,
  type SheetChoice,
  type SheetColumn,
} from "@/routes/accounts/statement-sheet-queries";
import { partyName, useParties } from "@/routes/parties/queries";
import { useBusiness } from "@/shell/use-business";

function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1">
      {options.map((o) => (
        <Button
          key={o.value}
          size="sm"
          variant={value === o.value ? "default" : "outline"}
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </Button>
      ))}
    </div>
  );
}

/**
 * Statement sheet: pick a customer or supplier, the period, whether to see every line or only what is still
 * unpaid, and which columns. The sheet below follows every choice, and the Excel file has exactly what is shown.
 */
export function StatementSheetPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { current } = useBusiness();
  const [choice, setChoice] = useState<SheetChoice>({
    partyId: "",
    side: "customer",
    view: "statement",
    from: "",
    to: "",
    includeSettled: false,
    columns: DEFAULT_COLUMNS,
  });
  const [fileLang, setFileLang] = useState<"en" | "ar">(i18n.language === "ar" ? "ar" : "en");
  const [saveError, setSaveError] = useState<unknown>(null);
  const set = (patch: Partial<SheetChoice>) => setChoice((c) => ({ ...c, ...patch }));
  const people = useParties("", choice.side);
  const sheet = useStatementSheet(current?.id, choice);

  function toggle(column: SheetColumn) {
    if (column === "date") return;
    set({
      columns: choice.columns.includes(column)
        ? choice.columns.filter((c) => c !== column)
        : [...choice.columns, column],
    });
  }

  function save(format: "xlsx" | "csv") {
    if (!current || !choice.partyId) return;
    setSaveError(null);
    downloadSheet(api, current.id, choice, format, fileLang).catch(setSaveError);
  }

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("sheet.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("sheet.intro")}</p>
      </header>

      <section
        aria-label={t("sheet.choose")}
        className="grid gap-x-6 gap-y-4 rounded-[1.25rem] border-[1.5px] bg-card p-4 sm:grid-cols-2 print:hidden"
      >
        <div className="flex flex-col gap-1.5">
          <span className="text-sm font-medium">{t("sheet.who")}</span>
          <Choice
            label={t("sheet.who")}
            value={choice.side}
            options={[
              { value: "customer", label: t("sheet.customers") },
              { value: "supplier", label: t("sheet.suppliers") },
            ]}
            onChange={(side) => set({ side, partyId: "" })}
          />
        </div>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t(`sheet.${choice.side}`)}
          <select
            className={cn(inputClass, "max-w-sm")}
            value={choice.partyId}
            onChange={(e) => set({ partyId: e.target.value })}
          >
            <option value="">{t("sheet.pick")}</option>
            {(people.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {partyName(p, i18n.language)}
              </option>
            ))}
          </select>
        </label>

        <div className="flex flex-col gap-1.5">
          <span className="text-sm font-medium">{t("sheet.show")}</span>
          <Choice
            label={t("sheet.show")}
            value={choice.view}
            options={[
              { value: "statement", label: t("sheet.viewStatement") },
              { value: "pending", label: t("sheet.viewPending") },
            ]}
            onChange={(view) => set({ view })}
          />
          {choice.view === "pending" && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={choice.includeSettled}
                onChange={(e) => set({ includeSettled: e.target.checked })}
              />
              {t("sheet.includeSettled")}
            </label>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("sheet.from")}
            <input
              type="date"
              className={cn(inputClass, "w-44")}
              value={choice.from}
              disabled={choice.view === "pending"}
              onChange={(e) => set({ from: e.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("sheet.to")}
            <input
              type="date"
              className={cn(inputClass, "w-44")}
              value={choice.to}
              onChange={(e) => set({ to: e.target.value })}
            />
          </label>
          {(choice.from || choice.to) && (
            <Button size="sm" variant="ghost" onClick={() => set({ from: "", to: "" })}>
              {t("sheet.allDates")}
            </Button>
          )}
        </div>

        <fieldset className="flex flex-col gap-2 sm:col-span-2">
          <legend className="mb-1 text-sm font-medium">{t("sheet.columnsTitle")}</legend>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {SHEET_COLUMNS.map((c) => (
              <label key={c} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={c === "date" || choice.columns.includes(c)}
                  disabled={c === "date"}
                  onChange={() => toggle(c)}
                />
                {t(`sheet.columns.${c}`)}
              </label>
            ))}
          </div>
        </fieldset>
      </section>

      {!choice.partyId && <p className="text-muted-foreground">{t("sheet.choosePrompt")}</p>}
      {sheet.isError && (
        <p role="alert" className="text-destructive">
          {t(`sheet.errors.${errorCode(sheet.error)}`, { defaultValue: t("sheet.errors.generic") })}
        </p>
      )}
      {sheet.data && (
        <section aria-label={t("sheet.preview")} className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 print:hidden">
            <Button onClick={() => save("xlsx")}>{t("sheet.excel")}</Button>
            <Button variant="outline" onClick={() => save("csv")}>
              {t("sheet.csv")}
            </Button>
            <Button variant="outline" onClick={() => window.print()}>
              {t("sheet.print")}
            </Button>
            <label className="flex items-center gap-2 text-sm">
              {t("sheet.fileLanguage")}
              <select
                className={cn(inputClass, "h-9 w-36")}
                value={fileLang}
                onChange={(e) => setFileLang(e.target.value as "en" | "ar")}
              >
                <option value="en">English</option>
                <option value="ar">العربية</option>
              </select>
            </label>
            {saveError !== null && (
              <span role="alert" className="text-sm text-destructive">
                {t(`sheet.errors.${errorCode(saveError)}`, { defaultValue: t("sheet.errors.generic") })}
              </span>
            )}
          </div>
          <StatementSheetGrid data={sheet.data} />
        </section>
      )}
    </div>
  );
}
