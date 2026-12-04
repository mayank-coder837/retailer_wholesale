# Phase 2B mega build plan: compliance, screens, people, and the extras

Written 2026-11-29 after the founder's reference menu (a retail ERP launcher: Inventory, Purchasing, Accounts, POS,
Reports, System setup) and a web research pass (sources at the end). Approach chosen by the founder's go-ahead:
**compliance first, dated against the 2027 e-invoicing deadlines, with the daily-use screens in parallel.**

Rules as in `phase2-build-plan.md`: small milestones, tests with the code, pushed as they land, questions that
change money or tax go to `docs/open-questions.md` with a marked default, provider integrations stay behind an
adapter. Sizes: S = under a day, M = 1 to 3 days, L = more.

## Dates that drive the order

| Date | What | Source |
| --- | --- | --- |
| 30 Oct 2026 | Businesses over AED 50m appoint an e-invoicing provider (ASP) | UAE MoF |
| 1 Jan 2027 | Mandatory e-invoicing for them | UAE MoF |
| 31 Mar 2027 | Everyone else appoints an ASP | UAE MoF |
| 1 Jul 2027 | Mandatory e-invoicing for businesses under AED 50m (our beachhead) | UAE MoF |

Penalties: AED 5,000 a month for not appointing, AED 100 per invoice issued outside the system. So the real ASP
adapter must be live and tested by early 2027; the provider choice is a founder decision (R31).

## Track A: Compliance (first)

| # | Milestone | Scope | Size | Needs |
| --- | --- | --- | --- | --- |
| A1 | VAT 201 audit file and lock | The VAT 201 draft by box already exists (`tax/returns.py`, M1.10b). Adds: reconciliation of the boxes to the VAT ledger accounts, FTA audit file (FAF) export, filed-return lock, bad-debt box | M | Accountant: R32 |
| A2 | Corporate tax 9% | Tag accounts as taxable / exempt / non-deductible, taxable-income worksheet, small business relief toggle, threshold AED 375,000 as a configurable value | M | Accountant: R33 |
| A3 | Real e-invoicing provider adapter | Replace the recording adapter with the chosen ASP; send on post, status polling, retries, credit notes, rejected-invoice workflow, 51/49 field validation | L | Founder: R31 |
| A4 | Country adapters | Interface for KSA (ZATCA clearance) and Oman; no build until a customer needs it | M | Later |
| A5 | Audit and retention | 5-year retention check, immutable export of the audit log, FTA inspection pack | S | None |

## Track B: Screens for features that are API-only today

| # | Milestone | Scope | Size |
| --- | --- | --- | --- |
| B1 | Launcher home | The six-area menu from the reference screenshot (Inventory, Purchasing, Accounts, POS, Reports, Setup) as the first screen, with shortcuts to the daily actions | S (DONE 2026-12-02, reshaped: the home page plus a right-hand "All features" rail of six dropdown groups; see `docs/design/command.md`. Features not built yet open a "coming soon" page and are tagged Soon; add each real screen to `apps/web/src/shell/features.ts` as it lands) |
| B2 | POS sale screen | Barcode scan or search, quantity keys, split tender, hold and recall, receipt print, X and Z reports, shift open and close, offline queue | L (first version DONE 2026-12-02: `/till`; set up a till, open a shift, search or scan an item, price from the pricing engine or typed, VAT preview, cash and card split with change, receipt, running X report, close with a cash count; end-to-end tested against the real API. 2026-12-04: scan by barcode picks the exact unit, selling to a named customer on account, receipt and Z report printing on an 80 mm slip, hold and recall, returns at the till with a refund from the drawer or card (R38), and the offline queue are done) |
| B3 | Approvals inbox | Waiting list, approve or reject with reason, the rules screen | M (DONE 2026-12-02: `/approvals`, linked from the rail; unit-tested, not yet clicked through against the real API) |
| B4 | Bank reconciliation | Import statement, suggested matches, manual match, reconciled-to-date report | M (DONE 2026-12-02: `/bank`; account picker, reconciliation summary, import, auto-match, match and undo; loads against the real API, matching a real statement not yet tried) |
| B5 | Stock count and reorder | Count sheets on screen and by handheld scan, variance review, reorder list to a draft PO | M (stock count DONE 2026-12-02: `/stock-counts` list, sheet, finish into a draft adjustment, cancel; checked against the real API. The reorder levels and suggestions screen is done 2026-12-04, `/reorder`. Still to do: handheld scan) |
| B6 | E-invoice status | Status list, resend, rejection reasons | S |
| B7 | Reminders and statements | Policy screen, staged run review, send, history | M (DONE 2026-12-02: `/reminders`; policy, run now, remind one customer, history; checked against the real API; messages stay recorded until a provider is connected, R27. Customer statements are done 2026-12-04, see D3) |
| B8 | Cost centres and sync conflicts | Tag on entry, profit by centre, conflict list with restore | S (DONE 2026-12-04: `/cost-centres`, `/sync-conflicts`, tag on drafts) |
| B9 | Reports gaps | Register summary, invoice history, PO reports (open, pending receipt), sales summary, PDF export | M (DONE 2026-12-04: registers, summaries, open orders, Excel/CSV/print on every report) |
| B10 | Setup screens | POS, purchase and inventory setup grouped like the reference | S (DONE 2026-12-04: `/settings`) |

## Track C: People (new module)

| # | Milestone | Scope | Size | Needs |
| --- | --- | --- | --- | --- |
| C1 | Employees | Records, documents with expiry alerts (visa, Emirates ID, labour card), bilingual names | M (DONE 2026-12-04: `/employees`) | None |
| C2 | Attendance and leave | Leave types, balances, public holidays, approvals | M | R34 |
| C3 | Payroll | Salary structures, allowances, deductions, overtime, advances and loans, posting to the ledger | L (DONE 2026-12-04: `/payroll`; overtime is typed as an addition and advances are a deduction, no loan schedule) | Accountant: R35 |
| C4 | WPS file | Salary information file (SIF) for the bank or exchange house, with the current remark codes | M (DONE 2026-12-04: MOHRE EDR/SCR layout; run it through the bank checker once) | R35 |
| C5 | Gratuity | End-of-service calculation by service length and basic salary, accrual, settlement | M (calculation and monthly accrual DONE 2026-12-04; settlement is a manual journal) | R36 |

## Track D: Sales and customers

| # | Milestone | Scope | Size |
| --- | --- | --- | --- |
| D1 | Credit limits | Limit per customer, warn or block at order and invoice, override with approval | S |
| D2 | Loyalty, vouchers, gift cards | Points earn and burn, vouchers and coupons, gift-card liability account, redeem as a tender | L |
| D3 | Statements by WhatsApp or email | Customer statement and invoice sending through the messaging adapter, delivery status | M (statements DONE 2026-12-04, recorded until a provider is connected, R27; invoices by message not built) |
| D4 | Recurring documents | Recurring invoices and bills on a schedule | S |
| D5 | Price history and margin | Last price per customer, margin on each line and document, below-cost warning | S |

## Track E: Stock

| # | Milestone | Scope | Size | Needs |
| --- | --- | --- | --- | --- |
| E1 | Batch and expiry | Batches on receipt and sale, expiry list, first-expiry-first-out | L | None |
| E2 | Barcodes | EAN-13 label printing; weighing-scale price and weight barcodes | M (label printing DONE 2026-12-04: `/inventory/labels`; scale price and weight barcodes still to do) | None |
| E3 | Serial numbers | IMEI and serial tracking in and out | L | R24 |
| E4 | Landed cost | Freight, duty and clearing spread onto received items | L | R23 |
| E5 | Inter-branch requests | Request, approve, transfer, receive, in-transit stock | M | None |

## Track F: Finance

| # | Milestone | Scope | Size | Needs |
| --- | --- | --- | --- | --- |
| F1 | Multi-currency | Foreign-currency documents, rates, realised and unrealised gain or loss | L | R24 |
| F2 | Fixed assets | Register, depreciation run, disposal | M | R37 |
| F3 | Budgets | Budget per account and cost centre, budget versus actual | M | None |
| F4 | Cheque printing | Print on bank layouts for issued cheques | S | None |

## Track G: Control and Phase 3

| # | Milestone | Scope |
| --- | --- | --- |
| G1 | Daily closing report | Cash, sales, receipts, variances for the day, one printout |
| G2 | Activity viewer | Search the audit log by user, document, date |
| G3 | Backup reminders and health | Last backup age on the home screen, alerts |
| G4 | B2B ordering portal | Customers place orders against their price list |
| G5 | Van and route sales, commission | Route plan, van stock, salesperson commission |
| G6 | Public API and webhooks | Keys, scopes, rate limits |

## Order of work

1. B1 launcher home (started in this session), then A1 and A5 (no outside dependency beyond answers).
2. B2 POS screen with B3 and B4 alongside: the screens that unlock what is already built.
3. A2, B5 to B10, D1, D4, D5, F4, G1 to G3: small items that fill the daily workflow.
4. Track C (people), the biggest new module, once R34 to R36 are answered.
5. A3 as soon as the provider is chosen, and no later than Q1 2027.
6. D2, D3, E1, E2, E5, F3, then the accountant-dependent E3, E4, F1, F2.
7. Phase 3 items (G4 to G6) after that.

## New questions (written to open-questions.md with defaults)

R31 e-invoicing provider; R32 VAT 201 treatment of edge cases; R33 corporate tax tagging and relief; R34 leave
policy defaults; R35 payroll structure and WPS bank format; R36 gratuity rules; R37 depreciation methods.

## Sources

UAE e-invoicing timeline and penalties (Avalara, Tradeshift, Zoho); UAE ERP feature norms (TrueBays); WPS and
gratuity (Zoho Payroll, Uppersetup); UAE POS norms (Queuebuster); GCC e-invoicing (Banqup, VATupdate).
