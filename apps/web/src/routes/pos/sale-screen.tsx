import { useQueries } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { inputClass } from "@/components/field";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { unwrap, useProducts } from "@/routes/catalog/queries";
import {
  cartTotals,
  parseScaled,
  plusOne,
  settle,
  show,
  toDecimal,
  type CartLine,
} from "@/routes/pos/pos-math";
import { useParties } from "@/routes/parties/queries";
import { isUnreachable, type OfflineQueue } from "@/routes/pos/offline-queue";
import { loadHeld, saveHeld, type CartItem, type HeldSale } from "@/routes/pos/held-sales";
import { ReceiptSlip, type SlipLine } from "@/routes/pos/slips";
import { useSell, type PosSale, type PosSaleIn, type Product, type Quote } from "@/routes/pos/queries";
import { useCodeInfo } from "@/routes/tax/tax";
import { useBusiness } from "@/shell/use-business";
import { problemText } from "@/lib/problem";

type Line = CartItem;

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
export function SaleScreen({
  shiftId,
  registerName,
  queue,
}: {
  shiftId: string;
  registerName: string;
  queue: OfflineQueue;
}) {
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
  const [rung, setRung] = useState<{
    sale: PosSale;
    lines: SlipLine[];
    customer: string | null;
    when: Date;
  } | null>(null);
  const done = rung?.sale ?? null;
  const [addError, setAddError] = useState(false);
  const [customer, setCustomer] = useState<{ id: string; nameEn: string; nameAr: string } | null>(null);
  const [cq, setCq] = useState("");
  const [savedOffline, setSavedOffline] = useState(false);
  const [held, setHeld] = useState<HeldSale[]>(() => loadHeld(shiftId));
  const customers = useParties(cq.trim(), "customer");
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
  // A walk-in pays in full; a named customer may leave the rest on account.
  const canSell =
    totals.priced &&
    tendersOk &&
    (paid.owed === 0n || customer !== null) &&
    !paid.cardTooMuch &&
    !sell.isPending;
  const name = (l: Line) => (i18n.language === "ar" ? l.nameAr : l.nameEn);

  function addVariant(p: Product, variantId: string, sku: string, unit: string = p.base_unit) {
    setLines((ls) => {
      const same = ls.find((l) => l.variantId === variantId && l.unit === unit);
      if (same) return ls.map((l) => (l === same ? { ...l, qty: plusOne(l.qty) } : l));
      return [
        ...ls,
        {
          id: nextId.current++,
          variantId,
          sku,
          nameEn: p.name_en,
          nameAr: p.name_ar,
          unit,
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

  /** A scan: the barcode says the exact variant and unit (a carton code sells a carton). */
  async function addByScan(code: string): Promise<boolean> {
    setAddError(false);
    const found = await api.GET("/barcodes/{code}", { params: { path: { code } } });
    if (!found.data) return false;
    try {
      const p = unwrap(
        await api.GET("/products/{product_id}", { params: { path: { product_id: found.data.product_id } } }),
      );
      addVariant(p, found.data.variant_id, found.data.variant_sku, found.data.unit);
    } catch {
      setAddError(true);
    }
    return true;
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
    const sentKey = key.current;
    const body: PosSaleIn = {
      shift_id: shiftId,
      ...(customer ? { party_id: customer.id } : {}),
      price_mode: registered ? "vat_exclusive" : "no_vat",
      lines: lines.map((l, i) => ({
        variant_id: l.variantId,
        unit: l.unit,
        qty: l.qty.trim(),
        unit_price: priceOf(l, i),
      })),
      tenders,
    };
    sell.mutate(
      { key: sentKey, body },
      {
        onSuccess: (sale) => {
          setRung({
            sale,
            when: new Date(),
            customer: customer ? (i18n.language === "ar" ? customer.nameAr : customer.nameEn) : null,
            lines: lines.map((l, i) => ({
              name: name(l),
              qty: l.qty.trim(),
              unit: l.unit,
              price: priceOf(l, i) || "0",
              amount: toDecimal(cartTotals([cart[i]!]).net),
            })),
          });
          key.current = newKey();
        },
        // The branch PC cannot be reached: keep the sale on this PC; it goes out with the same key later.
        onError: (error) => {
          if (!isUnreachable(error)) return;
          queue.enqueue({ key: sentKey, body, at: new Date().toISOString(), total: show(totals.total) });
          key.current = newKey();
          setSavedOffline(true);
        },
      },
    );
  }

  function updateHeld(next: HeldSale[]) {
    setHeld(next);
    saveHeld(shiftId, next);
  }

  /** Sets the cart aside and clears the screen for the next customer. */
  function hold() {
    if (lines.length === 0) return;
    updateHeld([...held, { id: newKey(), at: new Date().toISOString(), lines, customer }]);
    setLines([]);
    setCustomer(null);
    setCash("");
    setCard("");
    setQ("");
    key.current = newKey();
  }

  function recall(h: HeldSale) {
    nextId.current = Math.max(nextId.current, ...h.lines.map((l) => l.id + 1));
    setLines(h.lines);
    setCustomer(h.customer);
    updateHeld(held.filter((x) => x.id !== h.id));
  }

  function newSale() {
    setRung(null);
    setSavedOffline(false);
    setLines([]);
    setCustomer(null);
    setCq("");
    setCash("");
    setCard("");
    setQ("");
    sell.reset();
  }

  if (savedOffline) {
    return (
      <section
        aria-label={t("till.offline.savedTitle")}
        className="flex flex-col gap-4 rounded-[1.5rem] border-[1.5px] bg-card p-[clamp(1.25rem,2.4vw,2rem)]"
      >
        <h2 className="font-display text-2xl font-semibold tracking-tight">{t("till.offline.savedTitle")}</h2>
        <p className="text-base">{t("till.offline.savedHint")}</p>
        <Button onClick={newSale} className="self-start">
          {t("till.receipt.newSale")}
        </Button>
      </section>
    );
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
          {Number(done.on_account) > 0 && (
            <>
              <dt className="text-muted-foreground">{t("till.receipt.onAccount")}</dt>
              <dd className="font-bold tabular-nums" data-testid="receipt-on-account">
                AED {trim2(done.on_account)}
              </dd>
            </>
          )}
        </dl>
        <p
          className="rounded-2xl bg-accent-soft px-5 py-4 font-display text-[clamp(1.6rem,1.2rem+1.2vw,2.4rem)] font-semibold text-accent-foreground"
          data-testid="change-due"
        >
          {t("till.receipt.change", { amount: trim2(done.change_given) })}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button onClick={newSale}>{t("till.receipt.newSale")}</Button>
          <Button variant="outline" onClick={() => window.print()}>
            {t("till.slip.printReceipt")}
          </Button>
        </div>
        <ReceiptSlip
          business={current}
          registerName={registerName}
          sale={rung!.sale}
          lines={rung!.lines}
          customer={rung!.customer}
          when={rung!.when}
        />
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
                // A scanned barcode ends with Enter: the barcode decides the item and unit; otherwise one
                // search match is added at once.
                if (e.key === "Enter" && q.trim() !== "") {
                  e.preventDefault();
                  const code = q.trim();
                  void addByScan(code).then((hit) => {
                    if (!hit && products.data?.length === 1) void addProduct(products.data[0]!.id);
                  });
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

        {held.length > 0 && (
          <div
            role="group"
            aria-label={t("till.held.title")}
            className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] bg-card p-4"
          >
            <h3 className="text-sm font-semibold">{t("till.held.title", { count: held.length })}</h3>
            <ul className="flex list-none flex-col gap-2 p-0">
              {held.map((h) => (
                <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span>
                    {new Intl.DateTimeFormat(i18n.language, {
                      timeStyle: "short",
                      timeZone: "Asia/Dubai",
                    }).format(new Date(h.at))}{" "}
                    · {t("till.held.items", { count: h.lines.length })}
                    {h.customer && ` · ${i18n.language === "ar" ? h.customer.nameAr : h.customer.nameEn}`}
                  </span>
                  <span className="flex gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={lines.length > 0}
                      title={lines.length > 0 ? t("till.held.cartNotEmpty") : undefined}
                      onClick={() => recall(h)}
                    >
                      {t("till.held.recall")}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => updateHeld(held.filter((x) => x.id !== h.id))}
                    >
                      {t("till.held.discard")}
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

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
        <div className="flex flex-col gap-1.5" role="group" aria-label={t("till.customer.title")}>
          {customer ? (
            <p className="flex items-center justify-between gap-2 rounded-xl bg-accent-soft px-3 py-2 text-sm font-semibold">
              <span>
                {t("till.customer.selling")}: {i18n.language === "ar" ? customer.nameAr : customer.nameEn}
              </span>
              <Button type="button" size="sm" variant="ghost" onClick={() => setCustomer(null)}>
                {t("till.customer.clear")}
              </Button>
            </p>
          ) : (
            <>
              <label className="flex flex-col gap-1 text-sm font-medium">
                {t("till.customer.label")}
                <input
                  type="search"
                  className={inputClass}
                  value={cq}
                  placeholder={t("till.customer.placeholder")}
                  onChange={(e) => setCq(e.target.value)}
                />
              </label>
              {cq.trim() !== "" && (
                <ul className="flex list-none flex-wrap gap-2 p-0">
                  {(customers.data ?? []).slice(0, 5).map((c) => (
                    <li key={c.id}>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setCustomer({ id: c.id, nameEn: c.name_en, nameAr: c.name_ar });
                          setCq("");
                        }}
                      >
                        {i18n.language === "ar" ? c.name_ar : c.name_en}
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
              <p className="text-xs text-muted-foreground">{t("till.customer.walkIn")}</p>
            </>
          )}
        </div>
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
              paid.owed > 0n && !customer ? "bg-destructive/10 text-destructive" : "bg-success/10",
            )}
            role="status"
          >
            {paid.owed > 0n
              ? t(customer ? "till.pay.onAccount" : "till.pay.owed", { amount: show(paid.owed) })
              : t("till.pay.change", { amount: show(paid.change) })}
          </p>
        )}
        {paid.cardTooMuch && <p className="text-sm text-destructive">{t("till.pay.cardTooMuch")}</p>}
        {sell.isError && (
          <p role="alert" className="text-sm text-destructive">
            {problemText(t, "till.errors", sell.error, "till.errors.generic")}
          </p>
        )}
        <Button size="lg" disabled={!canSell} onClick={ring}>
          {t("till.pay.complete")}
        </Button>
        <Button type="button" variant="outline" disabled={lines.length === 0} onClick={hold}>
          {t("till.held.hold")}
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
