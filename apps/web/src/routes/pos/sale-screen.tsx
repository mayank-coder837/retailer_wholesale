import { useQueries } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { errorCode, unwrap, useProducts } from "@/routes/catalog/queries";
import {
  cartTotals,
  parseScaled,
  plusOne,
  settle,
  show,
  toDecimal,
  type CartLine,
} from "@/routes/pos/pos-math";
import { useSell, type PosSale, type Product, type Quote } from "@/routes/pos/queries";
import { useCodeInfo } from "@/routes/tax/tax";
import { useBusiness } from "@/shell/use-business";

type Line = {
  id: number;
  variantId: string;
  sku: string;
  nameEn: string;
  nameAr: string;
  unit: string;
  taxCode: string;
  qty: string;
  /** What the cashier typed; until then the price comes from the pricing engine. */
  priceTyped: string | null;
};

/** "12.5000" shows as "12.5". */
function trim(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}

/** A fresh key for each sale; kept while a sale is being retried so it can ring only once. */
function newKey(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
}

/**
 * Ringing up a sale: find an item by name, SKU or barcode, set the quantity, take cash and/or card, and the
 * sale becomes a posted invoice with a receipt for each way of paying. Prices come from the pricing engine and
 * exclude VAT (R9); the amounts shown are an estimate, the server's figures are what is posted.
 */
export function SaleScreen({ shiftId }: { shiftId: string }) {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { current } = useBusiness();
  const registered = current?.vat_registered ?? true;
  const codeInfo = useCodeInfo("sales");
  const sell = useSell();
  const [q, setQ] = useState("");
  const products = useProducts(q.trim());
  const [lines, setLines] = useState<Line[]>([]);
  const [pickFrom, setPickFrom] = useState<Product | null>(null);
  const [cash, setCash] = useState("");
  const [card, setCard] = useState("");
  const [done, setDone] = useState<PosSale | null>(null);
  const [addError, setAddError] = useState(false);
  const nextId = useRef(1);
  const key = useRef(newKey());

  const rateOf = (l: Line) => (registered ? codeInfo(l.taxCode).rate : "0");
  const quotes = useQueries({
    queries: lines.map((l) => ({
      queryKey: ["till-quote", current?.id, l.variantId, l.unit, l.qty],
      enabled: !!current && !!parseScaled(l.qty, 6) && parseScaled(l.qty, 6) !== 0n,
      retry: false,
      queryFn: async (): Promise<Quote> =>
        unwrap(
          await api.POST("/pricing/quote", {
            body: { business_id: current!.id, variant_id: l.variantId, unit: l.unit, qty: l.qty.trim() },
          }),
        ),
    })),
  });
  const priceOf = (l: Line, i: number): string =>
    l.priceTyped ?? (quotes[i]?.data?.price ? trim(quotes[i]!.data!.price!) : "");

  const cart: CartLine[] = lines.map((l, i) => ({ qty: l.qty, price: priceOf(l, i), rate: rateOf(l) }));
  const totals = cartTotals(cart);
  const cashFils = cash.trim() === "" ? 0n : parseScaled(cash, 2);
  const cardFils = card.trim() === "" ? 0n : parseScaled(card, 2);
  const tendersOk = cashFils !== null && cardFils !== null;
  const paid = settle(totals.total, cashFils ?? 0n, cardFils ?? 0n);
  const canSell = totals.priced && tendersOk && paid.owed === 0n && !paid.cardTooMuch && !sell.isPending;
  const name = (l: Line) => (i18n.language === "ar" ? l.nameAr : l.nameEn);

  function addVariant(p: Product, variantId: string, sku: string) {
    setLines((ls) => {
      const same = ls.find((l) => l.variantId === variantId);
      if (same) return ls.map((l) => (l === same ? { ...l, qty: plusOne(l.qty) } : l));
      return [
        ...ls,
        {
          id: nextId.current++,
          variantId,
          sku,
          nameEn: p.name_en,
          nameAr: p.name_ar,
          unit: p.base_unit,
          taxCode: p.sales_tax_code ?? "SR",
          qty: "1",
          priceTyped: null,
        },
      ];
    });
    setPickFrom(null);
    setQ("");
  }

  async function addProduct(id: string) {
    setAddError(false);
    try {
      const p = unwrap(await api.GET("/products/{product_id}", { params: { path: { product_id: id } } }));
      const variants = p.variants.filter((v) => !v.archived_at);
      if (variants.length === 1) addVariant(p, variants[0]!.id, variants[0]!.sku);
      else if (variants.length > 1) setPickFrom(p);
      else setAddError(true);
    } catch {
      setAddError(true);
    }
  }

  function update(id: number, patch: Partial<Line>) {
    setLines((ls) => ls.map((l) => (l.id === id ? { ...l, ...patch } : l)));
  }

  function ring() {
    if (!canSell) return;
    const tenders = [
      ...(cashFils ? [{ method: "cash" as const, amount: toDecimal(cashFils) }] : []),
      ...(cardFils ? [{ method: "card" as const, amount: toDecimal(cardFils) }] : []),
    ];
    sell.mutate(
      {
        key: key.current,
        body: {
          shift_id: shiftId,
          price_mode: registered ? "vat_exclusive" : "no_vat",
          lines: lines.map((l, i) => ({
            variant_id: l.variantId,
            unit: l.unit,
            qty: l.qty.trim(),
            unit_price: priceOf(l, i),
          })),
          tenders,
        },
      },
      {
        onSuccess: (sale) => {
          setDone(sale);
          key.current = newKey();
        },
      },
    );
  }

  function newSale() {
    setDone(null);
    setLines([]);
    setCash("");
    setCard("");
    setQ("");
    sell.reset();
  }

  if (done) {
    return (
      <section
        aria-label={t("till.receipt.title")}
        className="flex flex-col gap-4 rounded-[1.5rem] border-[1.5px] bg-card p-[clamp(1.25rem,2.4vw,2rem)]"
      >
        <h2 className="font-display text-2xl font-semibold tracking-tight">{t("till.receipt.title")}</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-base">
          <dt className="text-muted-foreground">{t("till.receipt.invoice")}</dt>
          <dd className="font-bold tabular-nums">{done.invoice_number ?? "—"}</dd>
          <dt className="text-muted-foreground">{t("till.total")}</dt>
          <dd className="font-bold tabular-nums">AED {trim2(done.total)}</dd>
          <dt className="text-muted-foreground">{t("till.vat")}</dt>
          <dd className="tabular-nums">AED {trim2(done.tax_total)}</dd>
        </dl>
        <p
          className="rounded-2xl bg-accent-soft px-5 py-4 font-display text-[clamp(1.6rem,1.2rem+1.2vw,2.4rem)] font-semibold text-accent-foreground"
          data-testid="change-due"
        >
          {t("till.receipt.change", { amount: trim2(done.change_given) })}
        </p>
        <Button onClick={newSale} className="self-start">
          {t("till.receipt.newSale")}
        </Button>
      </section>
    );
  }

  return (
    <div className="flex flex-wrap items-start gap-5">
      <section aria-label={t("till.cart.title")} className="flex min-w-0 flex-[3_1_26rem] flex-col gap-3">
        <div className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] bg-card p-4">
          <label className="flex flex-col gap-1 text-sm font-medium">
            {t("till.search.label")}
            <input
              type="search"
              className={inputClass}
              value={q}
              placeholder={t("till.search.placeholder")}
              onChange={(e) => {
                setQ(e.target.value);
                setPickFrom(null);
              }}
              onKeyDown={(e) => {
                // A scanned barcode ends with Enter: one match is added at once.
                if (e.key === "Enter" && products.data?.length === 1) {
                  e.preventDefault();
                  void addProduct(products.data[0]!.id);
                }
              }}
            />
          </label>
          {addError && (
            <p role="alert" className="text-sm text-destructive">
              {t("till.search.addFailed")}
            </p>
          )}
          {q.trim() !== "" && products.data && products.data.length === 0 && (
            <p className="text-sm text-muted-foreground">{t("till.search.none")}</p>
          )}
          {q.trim() !== "" && !pickFrom && (
            <ul className="flex list-none flex-wrap gap-2 p-0">
              {(products.data ?? []).slice(0, 8).map((p) => (
                <li key={p.id}>
                  <Button variant="outline" size="sm" onClick={() => void addProduct(p.id)}>
                    {i18n.language === "ar" ? p.name_ar : p.name_en}
                    <span className="text-xs text-muted-foreground">{p.sku}</span>
                  </Button>
                </li>
              ))}
            </ul>
          )}
          {pickFrom && (
            <div
              role="group"
              aria-label={t("till.search.chooseVariant")}
              className="flex flex-wrap items-center gap-2"
            >
              <span className="text-sm font-medium">{t("till.search.chooseVariant")}</span>
              {pickFrom.variants
                .filter((v) => !v.archived_at)
                .map((v) => (
                  <Button
                    key={v.id}
                    size="sm"
                    variant="outline"
                    onClick={() => addVariant(pickFrom, v.id, v.sku)}
                  >
                    {v.sku}
                  </Button>
                ))}
            </div>
          )}
        </div>

        <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
          <table className="w-full min-w-[30rem] border-collapse text-sm">
            <thead>
              <tr className="bg-muted text-xs text-muted-foreground">
                <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                  {t("till.cart.item")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                  {t("till.cart.qty")}
                </th>
                <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                  {t("till.cart.price")}
                </th>
                <th scope="col" className="px-4 py-2.5 text-end font-semibold">
                  {t("till.cart.amount")}
                </th>
                <th scope="col" className="px-2 py-2.5">
                  <span className="sr-only">{t("till.cart.remove")}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {lines.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-muted-foreground">
                    {t("till.cart.empty")}
                  </td>
                </tr>
              )}
              {lines.map((l, i) => {
                const amount = cartTotals([cart[i]!]);
                return (
                  <tr key={l.id} className="border-t align-middle" data-testid={`cart-${l.sku}`}>
                    <th scope="row" className="px-4 py-2 text-start font-semibold">
                      {name(l)}
                      <span className="block text-xs font-normal text-muted-foreground">
                        {l.sku} · {l.unit}
                      </span>
                    </th>
                    <td className="px-2 py-2 text-end">
                      <input
                        inputMode="decimal"
                        aria-label={t("till.cart.qtyFor", { item: name(l) })}
                        className={cn(inputClass, "h-9 w-20 text-end tabular-nums")}
                        value={l.qty}
                        onChange={(e) => update(l.id, { qty: e.target.value })}
                      />
                    </td>
                    <td className="px-2 py-2 text-end">
                      <input
                        inputMode="decimal"
                        aria-label={t("till.cart.priceFor", { item: name(l) })}
                        className={cn(inputClass, "h-9 w-24 text-end tabular-nums")}
                        value={priceOf(l, i)}
                        placeholder={quotes[i]?.isError ? t("till.cart.noPrice") : ""}
                        onChange={(e) => update(l.id, { priceTyped: e.target.value })}
                      />
                    </td>
                    <td className="px-4 py-2 text-end font-semibold tabular-nums">
                      {amount.priced ? show(amount.net) : "—"}
                    </td>
                    <td className="px-2 py-2 text-end">
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={t("till.cart.removeFor", { item: name(l) })}
                        onClick={() => setLines((ls) => ls.filter((x) => x.id !== l.id))}
                      >
                        ✕
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section
        aria-label={t("till.pay.title")}
        className="flex min-w-[min(100%,18rem)] flex-[1_1_18rem] flex-col gap-3 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">{t("till.net")}</dt>
          <dd className="tabular-nums">{totals.priced ? show(totals.net) : "—"}</dd>
          <dt className="text-muted-foreground">{t("till.vat")}</dt>
          <dd className="tabular-nums">{totals.priced ? show(totals.vat) : "—"}</dd>
          <dt className="font-bold">{t("till.total")}</dt>
          <dd className="text-xl font-bold tabular-nums" data-testid="till-total">
            {totals.priced ? show(totals.total) : "—"}
          </dd>
        </dl>
        <p className="text-xs text-muted-foreground">{t("till.estimate")}</p>

        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.pay.cash")}
          <div className="flex gap-2">
            <input
              inputMode="decimal"
              className={cn(inputClass, "tabular-nums")}
              value={cash}
              aria-invalid={cashFils === null}
              onChange={(e) => setCash(e.target.value)}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!totals.priced}
              onClick={() =>
                setCash(
                  toDecimal(totals.total - (cardFils ?? 0n) > 0n ? totals.total - (cardFils ?? 0n) : 0n),
                )
              }
            >
              {t("till.pay.exact")}
            </Button>
          </div>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("till.pay.card")}
          <div className="flex gap-2">
            <input
              inputMode="decimal"
              className={cn(inputClass, "tabular-nums")}
              value={card}
              aria-invalid={cardFils === null || paid.cardTooMuch}
              onChange={(e) => setCard(e.target.value)}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!totals.priced}
              onClick={() => {
                setCard(toDecimal(totals.total));
                setCash("");
              }}
            >
              {t("till.pay.fullCard")}
            </Button>
          </div>
        </label>

        {totals.priced && tendersOk && (
          <p
            className={cn(
              "rounded-xl px-3 py-2 text-sm font-semibold",
              paid.owed > 0n ? "bg-destructive/10 text-destructive" : "bg-success/10",
            )}
            role="status"
          >
            {paid.owed > 0n
              ? t("till.pay.owed", { amount: show(paid.owed) })
              : t("till.pay.change", { amount: show(paid.change) })}
          </p>
        )}
        {paid.cardTooMuch && <p className="text-sm text-destructive">{t("till.pay.cardTooMuch")}</p>}
        {sell.isError && (
          <p role="alert" className="text-sm text-destructive">
            {t(`till.errors.${errorCode(sell.error)}`, { defaultValue: t("till.errors.generic") })}
          </p>
        )}
        <Button size="lg" disabled={!canSell} onClick={ring}>
          {t("till.pay.complete")}
        </Button>
      </section>
    </div>
  );
}

/** An API amount ("12.5000") as AED with two decimals ("12.50"). */
function trim2(value: string): string {
  const [whole = "0", fraction = ""] = value.split(".");
  return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${(fraction + "00").slice(0, 2)}`;
}
