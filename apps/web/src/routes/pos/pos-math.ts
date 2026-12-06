/**
 * The till's money maths, in exact integers (no floats). It mirrors the server's rules (A3): a line's amount is
 * quantity x unit price rounded half-up to the fils, and its VAT is that amount x rate / 100 rounded half-up.
 * The server's figures decide the sale; these are what the cashier sees while ringing it up.
 */

const TEN = 10n;
const pow10 = (n: number): bigint => TEN ** BigInt(n);

/** "12.5" at scale 4 is 125000n; null when it is not a non-negative decimal with at most `scale` decimals. */
export function parseScaled(text: string, scale: number): bigint | null {
  const t = text.trim();
  const match = /^(\d{1,15})(?:\.(\d*))?$/.exec(t);
  if (!match) return null;
  const fraction = match[2] ?? "";
  if (fraction.length > scale) return null;
  return BigInt(match[1]! + fraction.padEnd(scale, "0"));
}

/** Integer division rounding half up (for non-negative numbers). */
function divRound(numerator: bigint, divisor: bigint): bigint {
  return (numerator * 2n + divisor) / (divisor * 2n);
}

/** quantity (up to 6 decimals) x unit price (up to 4 decimals), in fils; null when either is not a number. */
export function lineFils(qty: string, price: string): bigint | null {
  const q = parseScaled(qty, 6);
  const p = parseScaled(price, 4);
  if (q === null || p === null) return null;
  return divRound(q * p, pow10(8)); // scale 10 down to scale 2
}

/** VAT on an amount in fils at a rate such as "5" or "5.0000", half-up to the fils. */
export function vatFils(amount: bigint, rate: string): bigint {
  const r = parseScaled(rate, 4) ?? 0n;
  return divRound(amount * r, 100n * pow10(4));
}

export type CartLine = { qty: string; price: string; rate: string };

export type Totals = { net: bigint; vat: bigint; total: bigint; priced: boolean };

/** The sale's net, VAT and total; `priced` is false while any line has no valid quantity or price. */
export function cartTotals(lines: CartLine[]): Totals {
  let net = 0n;
  let vat = 0n;
  let priced = lines.length > 0;
  for (const l of lines) {
    const amount = lineFils(l.qty, l.price);
    if (amount === null || parseScaled(l.qty, 6) === 0n) {
      priced = false;
      continue;
    }
    net += amount;
    vat += vatFils(amount, l.rate);
  }
  return { net, vat, total: net + vat, priced };
}

/** A quantity plus one, exactly: "2.5" is "3.5". A quantity that is not a number counts as none. */
export function plusOne(qty: string): string {
  const total = (parseScaled(qty, 6) ?? 0n) + pow10(6);
  const s = total.toString().padStart(7, "0");
  const whole = s.slice(0, -6);
  const fraction = s.slice(-6).replace(/0+$/, "");
  return fraction ? `${whole}.${fraction}` : whole;
}

/** Fils as the decimal string the API takes: 12345n is "123.45". */
export function toDecimal(fils: bigint): string {
  const s = fils.toString().padStart(3, "0");
  return `${s.slice(0, -2)}.${s.slice(-2)}`;
}

/** Fils as shown to the cashier: 1234567n is "12,345.67". */
export function show(fils: bigint): string {
  const [whole = "0", cents = "00"] = toDecimal(fils).split(".");
  return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${cents}`;
}

/** What the customer hands over for a sale and what comes back: cash and card against the total. */
export function settle(
  total: bigint,
  cash: bigint,
  card: bigint,
): { paid: bigint; owed: bigint; change: bigint; cardTooMuch: boolean } {
  const paid = cash + card;
  return {
    paid,
    owed: paid >= total ? 0n : total - paid,
    change: paid > total ? paid - total : 0n,
    cardTooMuch: card > total,
  };
}

/** An API amount ("12.5000") with two decimals and thousands commas ("12.50"). */
export function fmt(value: string): string {
  const negative = value.startsWith("-");
  const [whole = "0", fraction = ""] = value.replace("-", "").split(".");
  const out = `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${(fraction + "00").slice(0, 2)}`;
  return negative ? `-${out}` : out;
}
