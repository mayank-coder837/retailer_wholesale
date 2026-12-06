import { useTranslation } from "react-i18next";

import { money } from "@/routes/accounts/queries";
import type { SheetColumn, SheetData, SheetRow } from "@/routes/accounts/statement-sheet-queries";

const MONEY: SheetColumn[] = ["bill", "paid", "balance"];

/** 2026-04-09 as 09-04-2026, the way the sheet is kept. */
function day(iso: string | null): string {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  return `${d}-${m}-${y}`;
}

function cell(row: SheetRow, column: SheetColumn, t: (key: string) => string): string {
  switch (column) {
    case "date":
      return day(row.day);
    case "invoice":
      return row.kind === "opening"
        ? t("sheet.opening")
        : row.kind === "on_account" && !row.invoice
          ? t("sheet.onAccount")
          : (row.invoice ?? "");
    case "paid_for":
      return row.paid_for ?? "";
    case "type":
      return row.doc_type ? t(`sheet.docTypes.${row.doc_type}`) : "";
    case "narration":
      return row.narration ?? "";
    case "bill":
      return row.bill ? money(row.bill) : "";
    case "paid":
      return row.paid ? money(row.paid) : "";
    case "balance":
      return row.balance !== null ? money(row.balance) : "";
    case "due":
      return day(row.due);
    case "days":
      return row.days ? String(row.days) : "";
  }
}

/**
 * The statement sheet as it will look in Excel: the yellow total band with the figure in green, the black header,
 * then a line for each bill, payment or discount. Only the chosen columns are drawn.
 */
export function StatementSheetGrid({ data }: { data: SheetData }) {
  const { t, i18n } = useTranslation();
  const columns = data.columns as SheetColumn[];
  const totalAt = columns.includes("balance") ? columns.indexOf("balance") : columns.length - 1;
  const name = i18n.language === "ar" && data.name_ar ? data.name_ar : data.name_en;
  const heading = (c: SheetColumn) =>
    t(`sheet.columns.${c === "balance" && data.view === "pending" ? "pending" : c}`);
  return (
    <div className="overflow-x-auto rounded-md border border-neutral-400 bg-white text-neutral-900 shadow-sm">
      <table className="w-full min-w-[34rem] border-collapse text-sm" aria-label={t("sheet.title")}>
        <thead>
          <tr>
            {columns.map((c, i) => (
              <th
                key={c}
                scope="col"
                data-testid={i === totalAt ? "sheet-total" : undefined}
                className={
                  "border border-neutral-500 px-3 py-2 text-start text-base font-bold " +
                  (i === totalAt ? "bg-[#92d050] text-end tabular-nums" : i > 0 ? "bg-[#ffff00]" : "bg-white")
                }
              >
                {i === 0 ? (
                  <span className="text-sm">{`${t(`sheet.${data.side}`)}: ${name}`}</span>
                ) : i === totalAt ? (
                  money(data.total_balance)
                ) : i === 1 ? (
                  t("sheet.totalBalance")
                ) : null}
              </th>
            ))}
          </tr>
          <tr>
            {columns.map((c) => (
              <th
                key={c}
                scope="col"
                className={
                  "border border-neutral-500 bg-black px-3 py-2 text-xs font-bold tracking-wide text-white " +
                  (MONEY.includes(c) || c === "days" ? "text-end" : "text-start")
                }
              >
                {heading(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row, r) => (
            <tr key={r} className={row.kind === "opening" ? "font-bold" : undefined}>
              {columns.map((c) => (
                <td
                  key={c}
                  className={
                    "border border-neutral-400 px-3 py-1.5 " +
                    (MONEY.includes(c) || c === "days" ? "text-end tabular-nums" : "text-start") +
                    (c === "paid" && row.paid ? " text-emerald-800" : "")
                  }
                >
                  {cell(row, c, t)}
                </td>
              ))}
            </tr>
          ))}
          {data.rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-3 py-6 text-center text-neutral-600">
                {t("sheet.nothing")}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <p className="border-t border-neutral-300 px-3 py-1.5 text-xs italic text-neutral-600">
        {data.currency} · {t("sheet.asOf")} {day(data.as_of)}
      </p>
    </div>
  );
}
