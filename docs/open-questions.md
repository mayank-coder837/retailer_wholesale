# Open questions

Round 1 is answered: every question below links to its decision in
[`decisions-round-1.md`](decisions-round-1.md) (founder, 11 Oct 2026; all interpretations confirmed). Only the
accountant reviews remain open.

## Still open — accountant review

| # | Review | Default in use meanwhile |
| --- | --- | --- |
| R1 | Every rule in [`posting-rules.md`](posting-rules.md) (all marked "default — to be confirmed by accountant"), and the default chart of accounts ([`uae_trading.json`](../apps/api/seeds/chart_of_accounts/uae_trading.json), M1.5) | As written |
| R2 | Negative-stock cost adjustment: revaluing negative quantities at the incoming cost, difference to "stock cost adjustment" under cost of sales ([A6](decisions-round-1.md#rules-to-build); posting rule 27) | As written |
| R4 | VAT round-off (L4): may a business round line VAT or total VAT beyond fils (e.g. to 0.05 or 1.00 AED)? This loosens A3 ("VAT per line to the fils, total = sum of lines, fixed for every business"), and rounding the total VAT breaks "total = sum of lines". Is it acceptable on a UAE tax invoice and in the VAT return, and if so, which account takes the difference? | Option built but off; A3 applies |
| R5 | Reversing a stock receipt after the average cost has moved (M1.7b, posting rule 33): the goods leave at the **current average**, and the difference to what they came in at goes to "stock cost adjustment" — rather than leaving at the original cost, which can leave a nonsense average on the remaining stock. Same for a reversed stock adjustment in, opening stock and a purchase return's reversal | As described (Cancel is exact: it removes the receipt as if it never happened and recosts later moves) |
| R3 | VAT 201 box mapping per tax code, and the Box 1 labels on the current EmaraTax form, before Phase 2 ([VAT 201 table](decisions-round-1.md#vat-201-box-mapping-a10)) | Mapping in `domain-model.md` → Tax; Box 1 as 1a Abu Dhabi, 1b Dubai, 1c Sharjah, 1d Ajman, 1e Umm Al Quwain, 1f Ras Al Khaimah, 1g Fujairah (M1.10b) |
| R6 | VAT-inclusive prices (M1.10): each line's VAT = gross × 5/105, rounded half-up to the fils, and net = gross − VAT, so net + VAT is exactly the price typed. Is this the treatment to use, rather than deriving the net first? | As described |
| R7 | Simplified tax invoice (M1.10): the law allows one when the customer is not VAT-registered, or is registered and the supply is AED 10,000 or less. We issue a simplified invoice only when the customer has no TRN, and a full tax invoice to every registered customer. Right, given e-invoicing will remove simplified invoices later? | As described; setting `vat.simplified_for_unregistered` (on) |
| R8 | Blocked input VAT (SR-B, e.g. entertainment) (M1.10): allowed on expense vouchers, expense, service and non-stock purchase lines; refused on stock lines, because adding VAT to stock would change its average cost. Is there a case where goods for stock carry blocked VAT? | As described |
| R9 | Suggested prices across price modes (M1.10d): price lists, promotions, base and minimum prices are taken as **excluding VAT**; a last price is in the mode its invoice was typed in. On a document typed **including VAT**, a suggestion excluding VAT (or the other way round) is not used: the price box stays empty with "Suggested price 12 (Excluding VAT): type this document's price". Should the screen instead convert (12 → 12.60, and 12.60 → 12, rounding to the fils), and should price lists say which mode they hold? | Not converted; lists exclude VAT |
| R10 | Profit not yet closed into equity (M1.11): there is no year-end closing yet, so the balance sheet shows it as two equity lines — **profit for the fiscal year to date** and **earlier years' profit**. Should earlier years' profit be labelled "retained earnings", and when closing comes, should it post a closing journal or stay a report-only roll-forward? | Two lines, report-only |
| R11 | Opening date and income / expense accounts (M1.12): a trial balance taken mid-year has income and expense balances too. They are imported as given, dated the opening date, so profit to date is right for the year; a report starting the next day shows only new activity. Or should they be closed to retained earnings first? | Imported as given |
| R12 | VAT on imported outstanding invoices (M1.12): imported bills carry no VAT split — their VAT was reported in the old system's returns, so the VAT return here leaves them out; the VAT payable / receivable balances come in through the trial balance. Confirm? | Not in the VAT return |
| R13 | Control accounts in an imported trial balance (M1.12): receivables, payables and inventory are not posted from the trial balance; they come from the imported bills and stock, and any difference stays in `opening_balance_equity` and is shown by the reconciliation (never forced to zero). Or should a difference go to a suspense account? | Difference stays in opening balance equity |
| R14 | Tally exports (M1.12c): the XML reader follows Tally's documented structure, including the Dr / Cr sign and group mapping. Please send one real export (ledger masters with bills, and stock items) so it can be checked. | Built from the documented structure |
| R15 | Opening stock at zero cost (M1.12b-2): the import refuses a cost of zero, because a blank cost exported as 0 would bring the goods in at no value and make their average cost zero (later sales would show no cost of goods sold). If some goods really cost nothing (free samples), how should they come in? | Refused; enter the real cost |
| R16 | Two branches of one business and the cost pool (M2.1): the moving average is one pool per business and every stock move takes the next number in a per-business order (`stock_move.seq`). Two branch PCs posting stock for the same business at the same time would each number from their own database, and each compute its own average. Options: (a) a pool per branch; (b) the cloud puts all stock moves in one order and re-costs (needs the cloud to be reachable to cost a sale); (c) one branch PC per business (no multi-branch stock for now). | Not built: sync carries one branch per business safely; a second branch posting stock for the same business is not supported until you choose |
| R17 | First upload of a PC that was set up before the cloud existed (M2.1): the cloud needs to know the account is genuine before it accepts a whole tenant. Suggested: you create the account on the cloud, it shows a one-time enrolment code, and the PC uses the code for its first upload. | Built so far: the tenant must already exist on the cloud (first upload done by the engine in tests); no enrolment screen |
| R18 | Two people editing the same customer, product or price at two places while one is offline (ADR 0011): the field-by-field rule needs a record of what each side changed. | Built (M2.1c): field by field, later edit wins, head office wins on control fields, every clash logged and restorable. Please confirm the control-field list in `app/modules/sync/service.py` (`CONTROL_FIELDS`) and that Owner-only access to the conflict list is right for now |
| R19 | Cloud region (M2.1): **settled by the founder: Mumbai (ap-south-1).** Supabase has no UAE or GCC region; the project `retailer` is already there. | Settled; revisit only if a customer needs UAE-resident data (PDPL) |
| R30 | Retail POS (P2.10): accounting for a till that is over or short at closing, card fees and settlement (card sales are booked straight into the bank account), returns at the till, price-override and discount rules for cashiers, receipt printer format (thermal roll), and whether walk-in sales should be simplified tax invoices | A POS sale is a normal sales invoice plus one receipt per way of paying (cash into the till account, card into the register's bank account), so VAT, stock and books follow the proven rules; a walk-in must pay in full, a named customer may leave the rest on account; change is never booked. Closing a shift records expected cash, counted cash and the difference on the shift, with no journal entry (an over/short account is your accountant's call). Returns and thermal printing are not built; the invoice prints as before. Offline: the till talks to the branch PC, which is local-first; a retry with the same Idempotency-Key never rings a sale twice |
| R31 | E-invoicing provider (A3): which accredited service provider do we connect to, and who pays for it (us, resold, or the customer's own)? | Recording adapter stays until chosen. Deadline: appoint by 31 Mar 2027 for businesses under AED 50m, live 1 Jul 2027. Compare 3 providers on ERP API, price per invoice, multi-entity support. |
| R32 | VAT 201 (A1): the draft return exists. Confirm treatment of reverse charge, imports through customs, bad-debt relief, and tourist refunds, and whether a filed return should lock the period | Draft boxes follow decisions-round-1 A10. A filed return locks its period for posting (reopen needs a permission and is audited). |
| R33 | Corporate tax (A2): which accounts are non-deductible or exempt, small business relief, free-zone qualifying income | Every account defaults to taxable and deductible; rate 9% above AED 375,000 as configurable values; no relief applied. |
| R34 | Leave (C2): annual leave days, sick leave rules, public holiday list, carry-over | 30 calendar days a year, UAE labour law sick-leave tiers, holidays editable per year, no carry-over. |
| R35 | Payroll and WPS (C3, C4): salary components, overtime rules, which bank or exchange house file format, and the current remark codes | Basic plus housing, transport and other allowances; overtime off; SIF in the standard MOHRE layout. |
| R36 | Gratuity (C5): rule by years of service, treatment of unpaid leave, and whether to accrue monthly | 21 days of basic per year for the first five years, 30 after; accrue monthly; unpaid leave excluded. |
| R37 | Fixed assets (F2): depreciation method and rates, and the treatment on disposal | Straight line by category life; disposal posts gain or loss to a separate account. |
| R38 | Returns at the till: who may refund, and is the refund always the sale's own tender? | A manager must approve (needs `sales_invoice.approve` plus the right to post a return and a payment); the customer is refunded in cash or to the card account the cashier picks, never more than the sale left unpaid-for; what the customer still owed on that sale is cleared first. The refund comes out of the open shift, so expected cash falls by it. A return posts a normal sales return on the sale's own prices and VAT, dated today. |
| R29 | Cost centres (P2.7): is one cost centre per document enough (a branch, a project), or must a single invoice split its lines across several; and should a sales or purchase screen force a choice | One cost centre per document, set on the draft (`PUT /documents/{id}/cost-centre`) and copied by posting onto every journal line, including the cancel or reversal, so a posted line never changes. Profit by cost centre adds up to the business's profit; lines of untagged documents show as "No cost centre". Line-level splits and a mandatory choice are not built |
| R28 | Exports and accountant access (P2.12): which reports must export (and as PDF as well as Excel), whether a firm's accountant should see several of their clients in one place, and whether saved report views and scheduled report e-mails are wanted | Seven reports export to Excel or CSV (trial balance, profit and loss, balance sheet, cash flow, day book, receivables and payables ageing) with exact two-decimal numbers and Arabic names. PDF: print the screen (the tax invoice already prints). An outside accountant is added by e-mail like any user and may use the new view-only role "Accountant (view only)" (sees and exports, changes nothing); an account in several clients switches between them with the existing account switcher. Saved views and scheduled e-mails are not built |
| R27 | Collection reminders (P2.11): which provider sends WhatsApp (WhatsApp Business needs an approved sender and message templates) and e-mail, how often and how firmly to chase, and whether customers may opt out | A per-business policy, off until the owner turns it on: remind N days after the oldest due date (default 1, 7, 14 and 30), on WhatsApp or e-mail, in English or Arabic, not below a minimum amount, each stage once per overdue spell. Messages go through a *recording* adapter that keeps them as sent without sending (real provider = one adapter + `SMARTBIZ_MESSAGING_PROVIDER`). The run is a button/endpoint today; a daily schedule is added once a provider exists. No opt-out list yet |
| R26 | E-invoicing (P2.9): the accredited service provider (ASP) is not chosen (the roadmap says by Jan 2027), and the FTA's final technical specification may differ from the Peppol PINT model this follows. Also: which documents must be sent (B2B only, or every tax invoice), and how soon after posting | The structured invoice (UBL 2.1, PINT-AE identifiers, VAT categories S/Z/E/O/AE) is built and checked from every posted tax invoice and return and kept with what happened; the only provider is a *recording* one that keeps it as sent without sending. A real provider is one adapter and one setting (`SMARTBIZ_EINVOICE_PROVIDER`). Sending is manual (a button), not automatic at posting |
| R25 | Stock counts and reorder (P2.6): what counts as "low stock" and how much to order? Does a count of a batch-tracked item need batch numbers for stock found on the shelf? Should a count freeze movements while it is open? | An item is low at or below its own minimum (set per item, per business); the order quantity is the maximum less on hand (default maximum: twice the minimum). Variance is counted less the quantity in the books when the count started, so legitimate movements during the count stay. Found stock of a batch item needs an existing batch; no freezing. The count only writes a draft stock adjustment: posting it follows the normal rules and approvals |
| R23 | Landed cost (P2.5): freight, duty and clearing added to received goods. Which account is credited (a clearing account the freight forwarder's bill debits, or a payable), how it is spread (value, quantity or weight; weight needs a weight per item), and what happens to stock already sold (the part of the cost on sold units goes to cost of sales)? It also has to enter the moving-average replay (rule 28) | Not built: waiting for the accountant, because a value-only stock move the replay does not know about would drift stock value from the inventory account |
| R24 | Multi-currency (P2.8): the home currency is AED (pegged to USD). Which rate source (manual daily rate, or a feed), realised and unrealised FX gain/loss accounts and revaluation timing, and whether bills and receipts in a foreign currency settle at the invoice rate | Not built: waiting for the accountant (it changes every posting rule) |
| R22 | Approval workflows (P2.4): which documents need approval, and on what? The concept names discount over X%, purchase order over AED Y and credit override. Should a requester be allowed to approve their own? Who approves when the business has one person? | Built on one rule shape: a document type with a total above a limit, per business, none set until the owner adds one. The requester may not approve their own (switch per rule). Approval is tied to the draft as it was: editing it asks again. Discount-percentage and credit-override rules are not built yet |
| R21 | Bank reconciliation (P2.3): how loose may automatic matching be, and should statement items with no ledger line (bank charges, interest) be posted from the reconciliation screen? | Match only on the exact amount, within 5 days (`WINDOW_DAYS`), a shared reference ranking first; every other line is matched by hand. Items missing from the books are listed, not posted: the accountant books them with a normal voucher |
| R20 | Year-end close (P2.2): accountant to say whether the books must carry hard closing entries (income and expenses zeroed into retained earnings on the last day) or whether the "soft close" is enough: months locked, year marked closed, prior years' profit carried by the balance sheet | Soft close: no entries written, so a closed year's profit and loss stays readable. Reopen is allowed to Owners with `fiscal_period.edit` |

Also for the accountant before e-invoicing go-live: an invoice already sent through the ASP can only be reversed
with a credit note, never cancelled ([A7](decisions-round-1.md#rules-to-build)).

## Answered — founder, after round 1

Labelled L1, L2, … so they never collide with round 1's F1–F7.

| # | Question | Decision |
| --- | --- | --- |
| L1 | Copy backups automatically to a folder the owner chooses (USB drive, NAS)? (12 Oct 2026) | **Yes.** Settings → This PC → Backups → "Copy to a USB drive or NAS": every new backup (daily, before updates, "back up now") is also copied there with the same rotation; a failed copy never fails the backup and shows on the page. A NAS share must accept the PC without a user name and password (shares with credentials: later). |
| L2 | Should uninstalling offer "remove all data"? (12 Oct 2026) | **Yes.** An interactive uninstall of a main PC asks, in English and Arabic, with "Keep data" as the default. Silent uninstalls and updates never delete data. |
| L3 | Round converted quantities to the base unit's decimals (1 yd → 0.91 m)? (15 Oct 2026) | **No — exact.** 1 yd = 0.9144 m; a unit's decimals limit only what is typed; a conversion that would need rounding is refused. |
| L4 | Round-off on money (15 Oct 2026) | **An option, off by default**, separately for the bill total, payment receipt, payment voucher, line VAT and total VAT: off / nearest / up / down, step 0.05, 0.25, 0.50 or 1.00 AED; the difference posts to the `rounding` account (posting rule 34). Amounts are always in fils (2 dp) at settlement points. VAT round-off stays off until the accountant answers R4. |

## Answered — round 1

### Founder — product and business

| # | Question | Answer |
| --- | --- | --- |
| F1 | Beachhead | UAE trading/wholesale SMBs — [F1](decisions-round-1.md#product-and-business-f1f7) |
| F2 | AI Tally assistant scope | Fast entry + one-time migration, no two-way sync — [F2](decisions-round-1.md#product-and-business-f1f7) |
| F3 | E-invoicing ASP | Not now; keep the adapter; choose by Jan 2027 — [F3](decisions-round-1.md#product-and-business-f1f7) |
| F4 | Team | Solo founder with Claude Code — [F4](decisions-round-1.md#product-and-business-f1f7) |
| F5 | Name and domain | **SmartBiz OS**, in one config value; no domain yet — [F5](decisions-round-1.md#product-and-business-f1f7) |
| F6 | Pricing tiers | Not yet — [F6](decisions-round-1.md#product-and-business-f1f7) |
| F7 | Hosting | Local Docker for development; free cloud tier for pilots; UAE region before real data — [F7](decisions-round-1.md#product-and-business-f1f7) |

### Desktop app

| # | Question | Answer |
| --- | --- | --- |
| D1 | Hosted URL or bundled? | Local-first like Tally: UI + API + PostgreSQL on each branch's main PC, cloud sync — [D1](decisions-round-1.md#desktop-app-d1d4), ADR 0008 |
| D2 | Offline scope | Everything in the office works offline — [D2](decisions-round-1.md#desktop-app-d1d4) |
| D3 | Code signing | Unsigned in development; buy before first customer release — [D3](decisions-round-1.md#desktop-app-d1d4) |
| D4 | Browser version | Yes, one codebase, against the cloud — [D4](decisions-round-1.md#desktop-app-d1d4) |

### Accountant topics (founder decisions)

| # | Question | Answer |
| --- | --- | --- |
| A1 | Posting rules | As written except A2, A6, A7, A8 — [A1](decisions-round-1.md#accounting-tax-and-posting-a1a12); review still open (R1) |
| A2 | PDC treatment | Memo until cleared, like Tally — [A2](decisions-round-1.md#rules-to-build) |
| A3 | VAT rounding | Per line, half-up, 2 dp; line and total VAT shown; no setting — [A3](decisions-round-1.md#rules-to-build) |
| A4 | Bill vs receipt price difference | Variance account — [A4](decisions-round-1.md#accounting-tax-and-posting-a1a12) |
| A5 | Cost pool | One moving average across all warehouses; no FIFO in MVP — [A5](decisions-round-1.md#rules-to-build), ADR 0006 |
| A6 | Negative stock | Allowed; Item Transfer to fix; negative-stock report — [A6](decisions-round-1.md#rules-to-build); review open (R2) |
| A7 | Cancel vs reverse | Both; Cancel frees the number — [A7](decisions-round-1.md#rules-to-build) |
| A8 | COGS timing | At invoice via goods delivered not invoiced; delivery note without prices — [A8](decisions-round-1.md#rules-to-build) |
| A9 | Pricing / promotions | Last price to this customer first; history panel; first match wins — [A9](decisions-round-1.md#rules-to-build) |
| A10 | VAT entry and VAT 201 | Exclusive / inclusive / no VAT; box mapping table — [A10](decisions-round-1.md#vat-201-box-mapping-a10); review open (R3) |
| A11 | Chart of accounts | Generic UAE trading chart — [A11](decisions-round-1.md#accounting-tax-and-posting-a1a12) |
| A12 | Gap-free numbering | Every document and voucher type — [A12](decisions-round-1.md#rules-to-build) |

### Technical

| # | Question | Answer |
| --- | --- | --- |
| T1 | Install missing tools | Yes, before M0.1 — [T1](decisions-round-1.md#technical-setup-t1t4) |
| T2 | Jobs | Celery in the cloud; in-process worker on branch PCs (ADR 0012) — [T2](decisions-round-1.md#technical-setup-t1t4) |
| T3 | LLM provider | **Still to decide.** M1.13 is built behind a `Planner` interface with a rule-based planner (en/ar); the model planner answers "not configured" until a provider and key are chosen — [T3](decisions-round-1.md#technical-setup-t1t4), [M1.13](milestones/m1.13-ai-tools.md) |
| T4 | Keep kickoff prompt | No — [T4](decisions-round-1.md#technical-setup-t1t4) |
