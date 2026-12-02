import { Link, useParams } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { errorCode } from "@/routes/catalog/queries";
import {
  useCancelCount,
  useFinishCount,
  useRecordCounts,
  useStockCount,
  type CountLine,
  type Uncounted,
} from "@/routes/counting/queries";

/** Quantities are shown without trailing zeros: "6.000000" reads as 6. */
function qty(value: string | null | undefined): string {
  if (value === null || value === undefined) return "";
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

/**
 * One stock count: the sheet of what the books say is on the shelf, a box for what was counted, and the
 * difference. Finish turns the differences into a draft stock adjustment; cancel throws the count away.
 */
export function CountSheetPage() {
  const { t, i18n } = useTranslation();
  const { countId } = useParams({ strict: false }) as { countId: string };
  const count = useStockCount(countId);
  const record = useRecordCounts(countId);
  const finish = useFinishCount(countId);
  const cancel = useCancelCount(countId);
  // What has been typed since the last save, by line.
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [uncounted, setUncounted] = useState<Uncounted>("skip");

  if (count.isPending) return <p>{t("common.loading")}</p>;
  if (count.isError || !count.data) {
    return (
      <p role="alert" className="text-destructive">
        {t("counting.errors.generic")}
      </p>
    );
  }
  const c = count.data;
  const open = c.status === "open";
  const name = (l: CountLine) => (i18n.language === "ar" ? l.name_ar : l.name_en);
  const valueOf = (l: CountLine) => typed[l.id] ?? qty(l.counted_qty);
  const dirty = Object.keys(typed).length > 0;

  function save() {
    const lines = Object.entries(typed)
      .filter(([, v]) => v.trim() !== "")
      .map(([line_id, counted_qty]) => ({ line_id, counted_qty: counted_qty.trim() }));
    record.mutate(lines, { onSuccess: () => setTyped({}) });
  }

  const error = [record, finish, cancel].find((m) => m.isError)?.error;

  return (
    <div className="flex max-w-5xl flex-col gap-5">
      <Link
        to="/stock-counts"
        className="self-start rounded-full border-[1.5px] bg-card px-4 py-2 text-sm font-semibold hover:bg-muted"
      >
        ← {t("counting.back")}
      </Link>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
            {t("counting.countOf", { date: c.count_date })}
          </h1>
          {c.note && <p className="text-muted-foreground">{c.note}</p>}
        </div>
        <span className="rounded-full bg-accent-soft px-3 py-1 text-xs font-bold text-accent-foreground">
          {t(`counting.statuses.${c.status}`)}
        </span>
      </header>

      {c.adjustment_document_id && (
        <p className="rounded-2xl bg-success/10 px-4 py-3">
          {t("counting.adjustment")}{" "}
          <Link
            to="/inventory/documents/$docId"
            params={{ docId: c.adjustment_document_id }}
            className="font-bold underline"
          >
            {t("counting.openAdjustment")}
          </Link>
        </p>
      )}

      <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
        <table className="w-full min-w-[34rem] border-collapse text-sm">
          <thead>
            <tr className="bg-muted text-start text-xs text-muted-foreground">
              <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                {t("counting.item")}
              </th>
              <th scope="col" className="px-3 py-2.5 text-end font-semibold">
                {t("counting.books")}
              </th>
              <th scope="col" className="px-3 py-2.5 text-end font-semibold">
                {t("counting.counted")}
              </th>
              <th scope="col" className="px-4 py-2.5 text-end font-semibold">
                {t("counting.difference")}
              </th>
            </tr>
          </thead>
          <tbody>
            {c.lines.map((l) => {
              const diff = l.variance === null ? "" : qty(l.variance);
              return (
                <tr key={l.id} className="border-t">
                  <th scope="row" className="px-4 py-2.5 text-start font-semibold">
                    {name(l)}
                    <span className="block text-xs font-normal text-muted-foreground">
                      {l.sku}
                      {l.batch_no ? ` · ${l.batch_no}` : ""} · {l.base_unit}
                    </span>
                  </th>
                  <td className="px-3 py-2.5 text-end tabular-nums">{qty(l.system_qty)}</td>
                  <td className="px-3 py-2.5 text-end">
                    {open ? (
                      <input
                        inputMode="decimal"
                        aria-label={t("counting.countedFor", { item: name(l) })}
                        className={cn(inputClass, "h-9 w-28 text-end tabular-nums")}
                        value={valueOf(l)}
                        onChange={(e) => setTyped((s) => ({ ...s, [l.id]: e.target.value }))}
                      />
                    ) : (
                      <span className="tabular-nums">{qty(l.counted_qty) || "—"}</span>
                    )}
                  </td>
                  <td
                    className={cn(
                      "px-4 py-2.5 text-end font-bold tabular-nums",
                      diff.startsWith("-") && "text-destructive",
                      diff && !diff.startsWith("-") && diff !== "0" && "text-success",
                    )}
                  >
                    {diff || "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {error !== undefined && (
        <p role="alert" className="text-destructive">
          {t(`counting.errors.${errorCode(error)}`, { defaultValue: t("counting.errors.generic") })}
        </p>
      )}

      {open && (
        <div className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4">
          <Button variant="outline" onClick={save} disabled={!dirty || record.isPending}>
            {t("counting.save")}
          </Button>
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("counting.uncounted")}
            <select
              className={cn(inputClass, "w-64")}
              value={uncounted}
              onChange={(e) => setUncounted(e.target.value as Uncounted)}
            >
              <option value="skip">{t("counting.skip")}</option>
              <option value="zero">{t("counting.zero")}</option>
            </select>
          </label>
          <Button onClick={() => finish.mutate(uncounted)} disabled={dirty || finish.isPending}>
            {t("counting.finish")}
          </Button>
          <Button variant="ghost" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
            {t("counting.cancel")}
          </Button>
          {dirty && <p className="basis-full text-sm text-muted-foreground">{t("counting.saveFirst")}</p>}
        </div>
      )}
    </div>
  );
}
