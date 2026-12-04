import { useQueries } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApi } from "@/api/use-api";
import { BarcodeSvg } from "@/components/barcode";
import { inputClass } from "@/components/field";
import { PrintSheet } from "@/components/print-sheet";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { errorCode, unwrap, useProducts, type Product } from "@/routes/catalog/queries";
import { lineFils, parseScaled, show, vatFils } from "@/routes/pos/pos-math";
import { useCodeInfo } from "@/routes/tax/tax";
import { useBusiness } from "@/shell/use-business";

/** One barcode of one item in one unit: a label can be printed for it. */
type LabelRow = {
  id: string;
  code: string;
  sku: string;
  nameEn: string;
  nameAr: string;
  unit: string;
  variantId: string;
  taxCode: string;
  copies: string;
};

type Size = "roll50x30" | "roll40x25" | "sheetA4";

/** Paper for each choice: a roll label is one page; an A4 sheet fits 3 x 8 labels. */
const SIZES: Record<Size, { page: string; margin: string; w: string; h: string; roll: boolean }> = {
  roll50x30: { page: "50mm 30mm", margin: "1.5mm", w: "47mm", h: "27mm", roll: true },
  roll40x25: { page: "40mm 25mm", margin: "1mm", w: "38mm", h: "23mm", roll: true },
  sheetA4: { page: "A4", margin: "8mm", w: "64mm", h: "33mm", roll: false },
};

function copiesOf(row: LabelRow): number {
  const n = Number(row.copies);
  return Number.isInteger(n) && n > 0 && n <= 500 ? n : 0;
}

function LabelCard({
  row,
  size,
  price,
  showArabic,
  language,
}: {
  row: LabelRow;
  size: Size;
  price: string | null;
  showArabic: boolean;
  language: string;
}) {
  const s = SIZES[size];
  const name = language === "ar" ? row.nameAr : row.nameEn;
  return (
    <div
      className="label-card"
      style={{
        width: s.w,
        height: s.h,
        boxSizing: "border-box",
        overflow: "hidden",
        padding: "1mm",
        display: "flex",
        flexDirection: "column",
        gap: "0.5mm",
        breakAfter: s.roll ? "page" : "auto",
        breakInside: "avoid",
        border: s.roll ? "none" : "0.2mm dotted #999",
        color: "#000",
        background: "#fff",
      }}
    >
      <div
        style={{ fontWeight: 700, fontSize: "9px", lineHeight: 1.15, maxHeight: "2.4em", overflow: "hidden" }}
      >
        {name}
      </div>
      {showArabic && language !== "ar" && (
        <div dir="rtl" style={{ fontSize: "9px", lineHeight: 1.15, maxHeight: "1.2em", overflow: "hidden" }}>
          {row.nameAr}
        </div>
      )}
      <div
        style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", fontSize: "8px" }}
      >
        <span>
          {row.sku} · {row.unit}
        </span>
        {price && <span style={{ fontSize: "13px", fontWeight: 800 }}>AED {price}</span>}
      </div>
      <BarcodeSvg code={row.code} height={34} className="label-bars" />
    </div>
  );
}

/** Barcode labels (E2): pick items, say how many of each, and print them for shelves, bags and cartons. */
export function BarcodeLabelsPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { current } = useBusiness();
  const registered = current?.vat_registered ?? true;
  const codeInfo = useCodeInfo("sales");
  const [q, setQ] = useState("");
  const products = useProducts(q.trim());
  const [rows, setRows] = useState<LabelRow[]>([]);
  const [size, setSize] = useState<Size>("roll50x30");
  const [withPrice, setWithPrice] = useState(true);
  const [showArabic, setShowArabic] = useState(true);
  const [needsBarcode, setNeedsBarcode] = useState<Product | null>(null);
  const [error, setError] = useState<string | null>(null);

  function addFrom(p: Product) {
    const mine = p.barcodes.map((b): LabelRow | null => {
      const variant = p.variants.find((v) => v.id === b.variant_id);
      if (!variant) return null;
      return {
        id: b.id,
        code: b.code,
        sku: variant.sku,
        nameEn: p.name_en,
        nameAr: p.name_ar,
        unit: b.unit,
        variantId: variant.id,
        taxCode: p.sales_tax_code ?? "SR",
        copies: "1",
      };
    });
    setRows((rs) => [
      ...rs,
      ...mine.filter((m): m is LabelRow => m !== null && !rs.some((r) => r.id === m.id)),
    ]);
  }

  async function pick(productId: string) {
    setError(null);
    setNeedsBarcode(null);
    try {
      const p = unwrap(
        await api.GET("/products/{product_id}", { params: { path: { product_id: productId } } }),
      );
      if (p.barcodes.length === 0) setNeedsBarcode(p);
      else addFrom(p);
      setQ("");
    } catch (e) {
      setError(errorCode(e));
    }
  }

  async function createBarcode(p: Product) {
    setError(null);
    const variant = p.variants.find((v) => !v.archived_at);
    if (!variant) return;
    try {
      const made = unwrap(
        await api.POST("/products/{product_id}/barcodes", {
          params: { path: { product_id: p.id } },
          body: { variant_id: variant.id, unit: p.base_unit, code: null, kind: "ean13" },
        }),
      );
      addFrom(made);
      setNeedsBarcode(null);
      setQ("");
    } catch (e) {
      setError(errorCode(e));
    }
  }

  // The shelf price: the pricing engine's price (excluding VAT) plus VAT, as a shopper expects to see it.
  const quotes = useQueries({
    queries: rows.map((r) => ({
      queryKey: ["label-quote", current?.id, r.variantId, r.unit],
      enabled: !!current && withPrice,
      retry: false,
      queryFn: async () =>
        unwrap(
          await api.POST("/pricing/quote", {
            body: { business_id: current!.id, variant_id: r.variantId, unit: r.unit, qty: "1" },
          }),
        ),
    })),
  });
  const priceOf = (r: LabelRow, i: number): string | null => {
    const quoted = quotes[i]?.data?.price;
    if (!withPrice || !quoted || parseScaled(quoted, 4) === null) return null;
    const net = lineFils("1", quoted);
    if (net === null) return null;
    const rate = registered ? codeInfo(r.taxCode).rate : "0";
    return show(net + vatFils(net, rate));
  };

  const total = rows.reduce((sum, r) => sum + copiesOf(r), 0);
  const s = SIZES[size];
  const cards = rows.flatMap((r, i) =>
    Array.from({ length: copiesOf(r) }, (_, n) => (
      <LabelCard
        key={`${r.id}-${n}`}
        row={r}
        size={size}
        price={priceOf(r, i)}
        showArabic={showArabic}
        language={i18n.language}
      />
    )),
  );

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <header>
        <h1 className="font-display text-[clamp(1.6rem,1.3rem+1vw,2.3rem)] font-medium leading-tight tracking-tight">
          {t("labels.title")}
        </h1>
        <p className="mt-1 text-muted-foreground">{t("labels.intro")}</p>
      </header>

      <section
        aria-label={t("labels.add")}
        className="flex flex-col gap-2 rounded-[1.25rem] border-[1.5px] bg-card p-4"
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          {t("labels.search")}
          <input
            type="search"
            className={cn(inputClass, "max-w-md")}
            value={q}
            placeholder={t("labels.searchPlaceholder")}
            onChange={(e) => {
              setQ(e.target.value);
              setNeedsBarcode(null);
            }}
          />
        </label>
        {q.trim() !== "" && (
          <ul className="flex list-none flex-wrap gap-2 p-0">
            {(products.data ?? []).slice(0, 10).map((p) => (
              <li key={p.id}>
                <Button variant="outline" size="sm" onClick={() => void pick(p.id)}>
                  {i18n.language === "ar" ? p.name_ar : p.name_en}
                  <span className="text-xs text-muted-foreground">{p.sku}</span>
                </Button>
              </li>
            ))}
          </ul>
        )}
        {needsBarcode && (
          <div
            role="status"
            className="flex flex-wrap items-center gap-3 rounded-xl bg-accent-soft px-3 py-2 text-sm"
          >
            <span>
              {t("labels.noBarcode", {
                item: i18n.language === "ar" ? needsBarcode.name_ar : needsBarcode.name_en,
              })}
            </span>
            <Button size="sm" onClick={() => void createBarcode(needsBarcode)}>
              {t("labels.createBarcode")}
            </Button>
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {t(`labels.errors.${error}`, { defaultValue: t("labels.errors.generic") })}
          </p>
        )}
      </section>

      <section aria-label={t("labels.list")} className="flex flex-col gap-3">
        {rows.length === 0 ? (
          <p className="text-muted-foreground">{t("labels.empty")}</p>
        ) : (
          <div className="overflow-x-auto rounded-[1.25rem] border-[1.5px] bg-card">
            <table className="w-full min-w-[34rem] border-collapse text-sm">
              <thead>
                <tr className="bg-muted text-xs text-muted-foreground">
                  <th scope="col" className="px-4 py-2.5 text-start font-semibold">
                    {t("labels.item")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-start font-semibold">
                    {t("labels.barcode")}
                  </th>
                  <th scope="col" className="px-2 py-2.5 text-end font-semibold">
                    {t("labels.copies")}
                  </th>
                  <th scope="col" className="px-2 py-2.5">
                    <span className="sr-only">{t("labels.remove")}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const label = i18n.language === "ar" ? r.nameAr : r.nameEn;
                  return (
                    <tr key={r.id} className="border-t">
                      <th scope="row" className="px-4 py-2 text-start font-semibold">
                        {label}
                        <span className="block text-xs font-normal text-muted-foreground">
                          {r.sku} · {r.unit}
                        </span>
                      </th>
                      <td className="px-2 py-2 font-mono" dir="ltr">
                        {r.code}
                      </td>
                      <td className="px-2 py-2 text-end">
                        <input
                          inputMode="numeric"
                          aria-label={t("labels.copiesFor", { item: label })}
                          className={cn(inputClass, "h-9 w-20 text-end tabular-nums")}
                          aria-invalid={copiesOf(r) === 0}
                          value={r.copies}
                          onChange={(e) =>
                            setRows((rs) =>
                              rs.map((x) => (x.id === r.id ? { ...x, copies: e.target.value } : x)),
                            )
                          }
                        />
                      </td>
                      <td className="px-2 py-2 text-end">
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={t("labels.removeFor", { item: label })}
                          onClick={() => setRows((rs) => rs.filter((x) => x.id !== r.id))}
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
        )}
      </section>

      {rows.length > 0 && (
        <section
          aria-label={t("labels.print")}
          className="flex flex-col gap-4 rounded-[1.25rem] border-[1.5px] bg-card p-4"
        >
          <div className="flex flex-wrap items-end gap-4">
            <label className="flex flex-col gap-1 text-sm font-medium">
              {t("labels.size")}
              <select
                className={cn(inputClass, "w-64")}
                value={size}
                onChange={(e) => setSize(e.target.value as Size)}
              >
                <option value="roll50x30">{t("labels.sizes.roll50x30")}</option>
                <option value="roll40x25">{t("labels.sizes.roll40x25")}</option>
                <option value="sheetA4">{t("labels.sizes.sheetA4")}</option>
              </select>
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" checked={withPrice} onChange={(e) => setWithPrice(e.target.checked)} />
              {t("labels.withPrice")}
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" checked={showArabic} onChange={(e) => setShowArabic(e.target.checked)} />
              {t("labels.withArabic")}
            </label>
            <Button disabled={total === 0} onClick={() => window.print()}>
              {t("labels.printButton", { count: total })}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">{t("labels.priceNote")}</p>
          <div
            aria-label={t("labels.preview")}
            className="flex flex-wrap gap-3 overflow-x-auto rounded-xl bg-muted p-3"
          >
            {rows.map((r, i) =>
              copiesOf(r) > 0 ? (
                <LabelCard
                  key={r.id}
                  row={r}
                  size={size}
                  price={priceOf(r, i)}
                  showArabic={showArabic}
                  language={i18n.language}
                />
              ) : null,
            )}
          </div>
        </section>
      )}

      <PrintSheet label={t("labels.title")} kind="labels">
        <style>{`@media print { @page labels { size: ${s.page}; margin: ${s.margin}; } }`}</style>
        <div
          style={{
            display: s.roll ? "block" : "grid",
            gridTemplateColumns: s.roll ? undefined : `repeat(3, ${s.w})`,
            gap: s.roll ? undefined : "0",
          }}
        >
          {cards}
        </div>
      </PrintSheet>
    </div>
  );
}
