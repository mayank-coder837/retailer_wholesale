import { useTranslation } from "react-i18next";

import { PrintSheet } from "@/components/print-sheet";
import type { PosSale, ShiftSummary } from "@/routes/pos/queries";
import type { Business } from "@/shell/use-business";

export type SlipLine = { name: string; qty: string; unit: string; price: string; amount: string };

/** An API amount ("12.5000") with two decimals and thousands commas ("12.50"). */
export function fmt(value: string): string {
  const negative = value.startsWith("-");
  const [whole = "0", fraction = ""] = value.replace("-", "").split(".");
  const out = `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${(fraction + "00").slice(0, 2)}`;
  return negative ? `-${out}` : out;
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", fontWeight: strong ? 700 : 400 }}>
      <span>{label}</span>
      <span style={{ fontVariantNumeric: "tabular-nums" }}>{value}</span>
    </div>
  );
}

const rule = { borderTop: "1px dashed #000", margin: "4px 0" } as const;

function Header({ business, title }: { business: Business | null; title: string }) {
  const { i18n } = useTranslation();
  const name = business ? (i18n.language === "ar" ? business.legal_name_ar : business.legal_name_en) : "";
  return (
    <div style={{ textAlign: "center" }}>
      <div style={{ fontWeight: 700, fontSize: "13px" }}>{name}</div>
      {business?.trn && <div>TRN {business.trn}</div>}
      <div style={{ marginTop: 2, fontWeight: 700 }}>{title}</div>
    </div>
  );
}

/** The customer's receipt for a till sale: items, VAT, how it was paid, change, and what stays on account. */
export function ReceiptSlip({
  business,
  registerName,
  sale,
  lines,
  customer,
  when,
}: {
  business: Business | null;
  registerName: string;
  sale: PosSale;
  lines: SlipLine[];
  customer: string | null;
  when: Date;
}) {
  const { t, i18n } = useTranslation();
  const stamp = new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Dubai",
  }).format(when);
  const net = (Number(sale.total) - Number(sale.tax_total)).toFixed(4);
  return (
    <PrintSheet label={t("till.slip.receipt")}>
      <Header business={business} title={t("till.slip.receipt")} />
      <div style={rule} />
      <Row label={t("till.receipt.invoice")} value={sale.invoice_number ?? "—"} />
      <Row label={stamp} value={registerName} />
      {customer && <Row label={t("till.customer.title")} value={customer} />}
      <div style={rule} />
      {lines.map((l, i) => (
        <div key={i} style={{ marginBottom: 3 }}>
          <div>{l.name}</div>
          <Row label={`${l.qty} ${l.unit} × ${fmt(l.price)}`} value={fmt(l.amount)} />
        </div>
      ))}
      <div style={rule} />
      <Row label={t("till.net")} value={fmt(net)} />
      <Row label={t("till.vat")} value={fmt(sale.tax_total)} />
      <Row label={t("till.total")} value={`AED ${fmt(sale.total)}`} strong />
      <div style={rule} />
      {Number(sale.cash_applied) > 0 && <Row label={t("till.shift.cash")} value={fmt(sale.cash_applied)} />}
      {Number(sale.card_applied) > 0 && <Row label={t("till.shift.card")} value={fmt(sale.card_applied)} />}
      {Number(sale.change_given) > 0 && <Row label={t("till.slip.change")} value={fmt(sale.change_given)} />}
      {Number(sale.on_account) > 0 && (
        <Row label={t("till.receipt.onAccount")} value={fmt(sale.on_account)} strong />
      )}
      <div style={{ textAlign: "center", marginTop: 6 }}>{t("till.slip.thanks")}</div>
    </PrintSheet>
  );
}

/** The Z report: the closed shift's totals and cash count, kept on paper for the owner. */
export function ZReportSlip({
  business,
  registerName,
  summary,
}: {
  business: Business | null;
  registerName: string;
  summary: ShiftSummary;
}) {
  const { t, i18n } = useTranslation();
  const fmtDate = (iso: string | null) =>
    iso
      ? new Intl.DateTimeFormat(i18n.language, {
          dateStyle: "medium",
          timeStyle: "short",
          timeZone: "Asia/Dubai",
        }).format(new Date(iso))
      : "—";
  const s = summary.shift;
  return (
    <PrintSheet label={t("till.slip.zReport")}>
      <Header business={business} title={t("till.slip.zReport")} />
      <div style={rule} />
      <Row label={t("till.register")} value={registerName} />
      <Row label={t("till.slip.opened")} value={fmtDate(s.opened_at)} />
      <Row label={t("till.slip.closed")} value={fmtDate(s.closed_at)} />
      <div style={rule} />
      <Row label={t("till.shift.sales")} value={String(summary.sales)} />
      <Row label={t("till.shift.total")} value={fmt(summary.total)} strong />
      <Row label={t("till.shift.cash")} value={fmt(summary.cash)} />
      <Row label={t("till.shift.card")} value={fmt(summary.card)} />
      <Row label={t("till.pay.onAccountLabel")} value={fmt(summary.on_account)} />
      <Row label={t("till.shift.changeGiven")} value={fmt(summary.change_given)} />
      <div style={rule} />
      <Row label={t("till.slip.float")} value={fmt(s.opening_float)} />
      <Row label={t("till.close.expected")} value={fmt(summary.expected_cash)} />
      <Row label={t("till.close.counted")} value={fmt(s.counted_cash ?? "0")} />
      <Row label={t("till.slip.difference")} value={fmt(s.difference ?? "0")} strong />
    </PrintSheet>
  );
}
