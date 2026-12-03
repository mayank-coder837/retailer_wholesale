import { useState } from "react";
import { useTranslation } from "react-i18next";

import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { errorCode } from "@/routes/catalog/queries";
import { fmt, parseScaled } from "@/routes/pos/pos-math";
import { useFindSale, useGiveBack, type PosReturn } from "@/routes/pos/queries";
import { useBusiness } from "@/shell/use-business";

/**
 * Taking a sale back at the till: find it by invoice number, say how much of each line comes back, and the
 * customer is refunded from the open shift's till (or card). A manager approves it on the server (R38).
 */
export function ReturnsPanel({ shiftId, hasCard }: { shiftId: string; hasCard: boolean }) {
  const { t, i18n } = useTranslation();
  const { current } = useBusiness();
  const find = useFindSale();
  const giveBack = useGiveBack();
  const [open, setOpen] = useState(false);
  const [number, setNumber] = useState("");
  const [qty, setQty] = useState<Record<string, string>>({});
  const [method, setMethod] = useState<"cash" | "card">("cash");
  const [done, setDone] = useState<PosReturn | null>(null);
  const sale = find.data;

  const picked = (sale?.lines ?? [])
    .map((l) => ({ line: l, qty: (qty[l.line_id] ?? "").trim() }))
    .filter((p) => p.qty !== "");
  const valid =
    picked.length > 0 &&
    picked.every((p) => {
      const n = parseScaled(p.qty, 6);
      return n !== null && n > 0n && n <= (parseScaled(p.line.qty_open, 6) ?? 0n);
    });

  function reset() {
    setOpen(false);
    setNumber("");
    setQty({});
    setMethod("cash");
    setDone(null);
    find.reset();
    giveBack.reset();
  }

  if (!open) {
    return (
      <div>
        <Button variant="outline" onClick={() => setOpen(true)}>
          {t("till.returns.open")}
        </Button>
      </div>
    );
  }

  const refunded = done ? Number(done.refund_cash) + Number(done.refund_card) : 0;

  return (
    <section
      aria-label={t("till.returns.title")}
      className="flex flex-col gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-display text-xl font-semibold tracking-tight">{t("till.returns.title")}</h2>
          <p className="text-sm text-muted-foreground">{t("till.returns.hint")}</p>
        </div>
        <Button variant="ghost" size="sm" onClick={reset}>
          {t("till.returns.close")}
        </Button>
      </div>

      {done ? (
        <div role="status" className="flex flex-col gap-2">
          <p className="font-bold">{t("till.returns.done", { number: done.return_number ?? "" })}</p>
          <p className="text-lg font-bold tabular-nums" data-testid="refund-due">
            {refunded > 0
              ? t(Number(done.refund_card) > 0 ? "till.returns.refundCard" : "till.returns.refundCash", {
                  amount: fmt(refunded.toFixed(4)),
                })
              : t("till.returns.noRefund")}
          </p>
          {Number(done.on_account_reduced) > 0 && (
            <p className="text-sm text-muted-foreground">
              {t("till.returns.onAccountReduced", { amount: fmt(done.on_account_reduced) })}
            </p>
          )}
          <div>
            <Button onClick={reset}>{t("till.returns.another")}</Button>
          </div>
        </div>
      ) : (
        <>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (current && number.trim()) {
                setQty({});
                find.mutate({ businessId: current.id, number });
              }
            }}
          >
            <label className="flex flex-col gap-1 text-sm font-medium">
              {t("till.returns.number")}
              <input
                className={cn(inputClass, "w-56")}
                value={number}
                placeholder="INV-2026-00001"
                onChange={(e) => setNumber(e.target.value)}
              />
            </label>
            <Button type="submit" disabled={find.isPending || !number.trim()}>
              {t("till.returns.find")}
            </Button>
          </form>
          {find.isError && (
            <p role="alert" className="text-sm text-destructive">
              {t(`till.errors.${errorCode(find.error)}`, { defaultValue: t("till.errors.generic") })}
            </p>
          )}
          {sale && sale.lines.length === 0 && (
            <p className="text-sm text-muted-foreground">{t("till.returns.nothingLeft")}</p>
          )}
          {sale && sale.lines.length > 0 && (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[26rem] border-collapse text-sm">
                  <thead>
                    <tr className="bg-muted text-xs text-muted-foreground">
                      <th scope="col" className="px-3 py-2 text-start font-semibold">
                        {t("till.cart.item")}
                      </th>
                      <th scope="col" className="px-3 py-2 text-end font-semibold">
                        {t("till.returns.canReturn")}
                      </th>
                      <th scope="col" className="px-3 py-2 text-end font-semibold">
                        {t("till.returns.bringsBack")}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sale.lines.map((l) => {
                      const label = (i18n.language === "ar" ? l.name_ar : l.name_en) ?? l.sku ?? "";
                      return (
                        <tr key={l.line_id} className="border-t">
                          <th scope="row" className="px-3 py-2 text-start font-semibold">
                            {label}
                          </th>
                          <td className="px-3 py-2 text-end tabular-nums">
                            {Number(l.qty_open)} {l.unit}
                          </td>
                          <td className="px-3 py-2 text-end">
                            <input
                              inputMode="decimal"
                              aria-label={t("till.returns.qtyFor", { item: label })}
                              className={cn(inputClass, "h-9 w-24 text-end tabular-nums")}
                              value={qty[l.line_id] ?? ""}
                              onChange={(e) => setQty({ ...qty, [l.line_id]: e.target.value })}
                            />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                {hasCard && (
                  <label className="flex flex-col gap-1 text-sm font-medium">
                    {t("till.returns.method")}
                    <select
                      className={cn(inputClass, "w-44")}
                      value={method}
                      onChange={(e) => setMethod(e.target.value as "cash" | "card")}
                    >
                      <option value="cash">{t("till.returns.cash")}</option>
                      <option value="card">{t("till.returns.card")}</option>
                    </select>
                  </label>
                )}
                <Button
                  disabled={!valid || giveBack.isPending}
                  onClick={() =>
                    giveBack.mutate(
                      {
                        shift_id: shiftId,
                        invoice_id: sale.invoice_id,
                        method,
                        lines: picked.map((p) => ({ line_id: p.line.line_id, qty: p.qty })),
                      },
                      { onSuccess: setDone },
                    )
                  }
                >
                  {t("till.returns.refund")}
                </Button>
              </div>
              {giveBack.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {t(`till.errors.${errorCode(giveBack.error)}`, { defaultValue: t("till.errors.generic") })}
                </p>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
