import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { todayIso, useBranches } from "@/routes/accounts/queries";
import { useStartCount, useStockCounts } from "@/routes/counting/queries";
import { useWarehouses } from "@/routes/inventory/queries";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";
import { DateInput } from "@/components/date-input";

/**
 * Stock counts (P2.6): start a count of one warehouse, then count against the sheet. The differences become a
 * draft stock adjustment when the count is finished (it needs approval first when a rule asks).
 */
export function StockCountsPage() {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const counts = useStockCounts(current?.id);
  const branches = useBranches(current?.id);
  const warehouses = useWarehouses((branches.data ?? []).map((b) => b.id));
  const start = useStartCount();
  const navigate = useNavigate();
  const [warehouseId, setWarehouseId] = useState("");
  const [date, setDate] = useState(todayIso());
  const [note, setNote] = useState("");
  const name = (x: { name_en: string; name_ar: string }) => (i18n.language === "ar" ? x.name_ar : x.name_en);
  const warehouseList = warehouses.data ?? [];
  const chosen = warehouseList.find((w) => w.id === (warehouseId || warehouseList[0]?.id));

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!current || !chosen) return;
    start.mutate(
      {
        business_id: current.id,
        branch_id: chosen.branch_id,
        warehouse_id: chosen.id,
        count_date: date,
        note: note.trim() || null,
        variant_ids: [],
      },
      {
        onSuccess: (count) => void navigate({ to: "/stock-counts/$countId", params: { countId: count.id } }),
      },
    );
  }

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("counting.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("counting.intro")}</p>
      </header>

      <form
        onSubmit={submit}
        aria-label={t("counting.start")}
        className="flex flex-wrap items-end gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("counting.warehouse")}
          <select
            className={cn(inputClass, "w-56")}
            value={chosen?.id ?? ""}
            onChange={(e) => setWarehouseId(e.target.value)}
          >
            {warehouseList.map((w) => (
              <option key={w.id} value={w.id}>
                {name(w)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("counting.date")}
          <DateInput
            className={cn(inputClass, "w-44")}
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        <label className="flex min-w-[min(100%,14rem)] flex-1 flex-col gap-1 text-sm font-medium">
          {t("counting.note")}
          <input
            className={inputClass}
            value={note}
            maxLength={500}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={start.isPending || !chosen || !date}>
          {t("counting.start")}
        </Button>
        {start.isError && (
          <p role="alert" className="basis-full text-destructive">
            {problemText(t, "counting.errors", start.error, "counting.errors.generic")}
          </p>
        )}
      </form>

      <section aria-label={t("counting.list")} className="flex flex-col gap-2">
        <h2 className="font-display text-xl font-semibold tracking-tight">{t("counting.list")}</h2>
        {counts.isPending && <p>{t("common.loading")}</p>}
        {counts.data && counts.data.length === 0 && (
          <p className="text-muted-foreground">{t("counting.none")}</p>
        )}
        <ul className="flex list-none flex-col gap-2 p-0">
          {(counts.data ?? []).map((c) => (
            <li key={c.id}>
              <Link
                to="/stock-counts/$countId"
                params={{ countId: c.id }}
                className="flex flex-wrap items-center gap-3 rounded-2xl border-[1.5px] bg-card px-4 py-3 hover:border-primary"
              >
                <span className="min-w-0 flex-1 font-semibold">
                  {t("counting.countOf", { date: c.count_date })}
                  {c.note && <span className="ms-2 font-normal text-muted-foreground">{c.note}</span>}
                </span>
                <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-bold text-accent-foreground">
                  {t(`counting.statuses.${c.status}`)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
