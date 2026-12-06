# The "Command" design (current UI)

Chosen by the founder from three directions drawn as Artifacts on 2026-12-01, then reshaped over several rounds. It
replaces the Ember layout. Light by default, dark by toggle, English and Arabic (right to left).

## What it is

| Part | Value |
| --- | --- |
| Brand bar | deep green `#0F3D2E` across the top: logo mark (gold tile with an S), business and account pickers, a feature search, language, theme, user and log out |
| Page | cool light `#EEF1EE`; white cards with large radii; pill controls |
| Accent | gold `#C8962E`, light gold `#E8C879`, pale gold `#F4E6C3` (also the "Soon" tags and the current-page highlight) |
| Type | DM Sans for text, Fraunces for headlines; both bundled (no internet needed on a branch PC) |
| Icons | a black and gold set of 30 flat illustrated icons, generated with ChatGPT and cut into single transparent PNGs (`apps/web/src/assets/icons`) |

## Layout

- **The page and the feature rail sit side by side; the rail is always on the physical right**, in English and in
  Arabic (the row is `dir="ltr"` and each side keeps its own text direction). On a narrow screen the rail drops below
  the page and the header has an "All features" button that scrolls to it.
- **Feature rail ("All features")**: six dropdown groups that follow how a trading business works:
  1 Procurement, 2 Inventory, 3 Sales & Distribution, 4 Finance & Banking, 5 Reports & Compliance, 6 Administration (people, access and setup). Group titles
  are 17px bold with a number, a subtitle, an item count and a chevron. A group opens when it holds the current page
  or when a search matches it; otherwise it stays as the person left it. The header search filters the rail.
- **Home** (`/dashboard`): a greeting hero (the day's sales), the six figures from the ledgers, pinned actions (new
  invoice, receipt, purchase bill, payment, items) and "Needs your attention", built only from real figures (low
  stock, cheques due, receivables). It shows no invented trend lines or activity.
- **A feature that is planned but not built** opens `/soon/<id>`: its icon, what it will do and a note that the rest of
  the list works today. These are approvals, stock count, barcode labels, till, reminders, bank matching, employees and
  payroll. They carry a "Soon" tag in the rail.

## Where the code is

- `apps/web/src/shell/features.ts`: the registry (group, feature, icon, the screen it opens, shortcut key).
- `apps/web/src/shell/feature-rail.tsx`, `app-shell.tsx`, `apps/web/src/routes/dashboard.tsx`, `soon.tsx`.
- Tokens in `apps/web/src/index.css`; strings under `rail`, `features`, `soon` and `dashboard` in `en.json` / `ar.json`.

To add a screen: add it to `features.ts` (point it at its route and drop the "no target" state) and add its title in
both languages. Rule for new screens: no fixed pixel widths for layout; use rem, fractions, `min()` and `clamp()`.

## Still to do

- Replace the "soon" pages with real screens as the Phase 2B plan builds them (`docs/milestones/phase2b-mega-build-plan.md`).
- A "Recent activity" feed on the home page needs an API for it; it is left out rather than faked.
- Dark mode colours are derived from the approved ones; replace them if the designer specifies exact values.
- If the founder wants the icons regenerated or restyled, the slicing steps are: generate one sheet, cut it into
  transparent PNGs (160px), and overwrite the files in `assets/icons` (same names).
