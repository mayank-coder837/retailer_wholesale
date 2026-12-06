/**
 * Held sales: a cart set aside while the cashier serves the next customer, kept on this PC under its shift (a
 * till is one PC, so nothing needs the server). It is forgotten when the shift closes.
 */
export type CartItem = {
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

export type HeldCustomer = { id: string; nameEn: string; nameAr: string };
export type HeldSale = { id: string; at: string; lines: CartItem[]; customer: HeldCustomer | null };

const key = (shiftId: string) => `smartbiz.till.held.${shiftId}`;

export function loadHeld(shiftId: string): HeldSale[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(key(shiftId)) ?? "[]");
    return Array.isArray(parsed) ? (parsed as HeldSale[]) : [];
  } catch {
    return [];
  }
}

export function saveHeld(shiftId: string, held: HeldSale[]): void {
  try {
    if (held.length === 0) localStorage.removeItem(key(shiftId));
    else localStorage.setItem(key(shiftId), JSON.stringify(held));
  } catch {
    // Private mode or a full disk: holding then lasts only until the page is closed.
  }
}
