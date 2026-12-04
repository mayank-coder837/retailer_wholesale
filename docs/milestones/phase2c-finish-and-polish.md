# Phase 2C: finish the half-built screens, then polish and ship the installer

Written 2026-12-04 on the founder's instruction: build the features still tagged "Soon", finish the till follow-ups,
finish the other half-done screens, apply migration 0032 to Supabase, polish, and only then rebuild the desktop
installer. Push after every change; one pull request at the end. Questions that change money or tax go to
`docs/open-questions.md` with a marked default (the payroll and gratuity ones are R35 and R36).

## Parts (the founder wraps up after each)

- **Part 1: till follow-ups. DONE 2026-12-04** (835 API tests, 199 web tests, lint clean; migration 0033 `pos_return`).
- **Part 2: barcode labels. DONE 2026-12-04** (`/inventory/labels`; EAN-13 or Code 128 through `jsbarcode`; web 201 tests).
- **Part 3: employees and payroll. DONE 2026-12-04** (`/employees`, `/payroll`; module `people`, migrations 0034 and 0035; API 855, web 208). Not built: leave and attendance (C2), salary loans (an advance is taken back as a deduction on the run), paying out gratuity on leaving (a manual journal against 2510).
- Part 3 was: employees and payroll. Part 4: the other half-done screens. Part 5: Supabase and the
  polish pass. Then the installer.

## Order

1. **Till follow-ups (B2).** Each is its own commit.
   1. Scan by barcode: a scan asks the barcode lookup first, so a carton barcode sells a carton (exact variant and
      unit); a typed name or SKU still searches. (The barcode field on items already exists on the product page.)
   2. Sell to a named customer on account: pick a customer; whatever is not paid stays as their bill.
   3. Receipt printing and the Z report printout: print-only layouts (80 mm roll) through the system print dialog.
   4. Hold and recall: a held sale is kept on the server for the shift (table `pos_held_sale`, migration 0033), so any
      the cashier can serve the next customer and recall it later.
   5. Returns at the till: a sales return against an invoice number, refunded in cash from the till (or card).
   6. Offline queue: a sale rung up while the API is unreachable is queued on this PC with its idempotency key and
      sent when the connection is back; the cashier sees how many are waiting.
2. **Barcode labels (E2).** Pick items, copies and a label size; EAN-13 / Code 128 drawn as SVG; print.
3. **People (C1, C3, C4, C5): employees and payroll.** New module `people` (migrations 0034+). Employees with
   documents and expiry alerts; salary structure, monthly payroll run posted to the ledger, WPS salary file (SIF),
   end-of-service gratuity. Defaults marked as R35 and R36.
4. **Half-done screens.** Reorder levels and suggestions into a draft PO (B5); customer statements by WhatsApp (B7);
   cost centres and sync conflicts (B8); report gaps (B9); setup screens (B10).
5. **Supabase:** apply migration 0032 (and the new ones) once the founder gives the connection.
6. **Polish and clean:** every new screen checked in English and Arabic, empty/loading/error states, `make lint`,
   `make test`, end-to-end specs; then the installer.

## Definition of done for each item

Tests with the code (API tests for permissions and isolation on any new table; web unit tests; an end-to-end spec
for money paths), the feature rail entry moved from "Soon" to its screen, translations in both languages.
