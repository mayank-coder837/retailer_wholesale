# The Ember ("amber") design

Source: the founder's Figma file `fhpqJCj90BvuYZnhTntbvV`, concept **01 — Ember / Deal workspace** (four frames:
desktop and mobile, light and dark). The file holds three generic CRM concepts (Ember, Signal, Folio); it does not
draw SmartBiz screens, so what is taken from it is the **visual language**. Screens still have to be laid out
for the product: dashboard, sales, purchases, stock, accounts, reports, settings.

## What the design says

| Part | Value |
| --- | --- |
| Surface (light) | cream `#F4F3EC` |
| Ink (text, primary buttons) | `#232720` |
| Cards | white `#FFFFFF`, corner radius **20px** (`--radius` 1.25rem), no heavy shadows |
| Accent | amber `#FCA24D`; deeper amber `#D78640`; pale amber `#FFD098`; browns `#634321`, `#251A0E` (text on amber) |
| Muted | sage `#9EADA0` |
| Type | **Manrope**; headline 38px Medium, line height 140%; small caps-style labels for section titles |
| Controls | pill shapes: the primary button is a dark ink pill with white text; filters and search are white pills; the active filter is an ink pill |
| Layout | wordmark top left with an amber underline, a floating "today" pill in the header, a slim rounded icon rail on the left, a big friendly headline, a row of three big numbers, cards in a grid, the card to look at first filled amber |
| Dark | same structure on a near-black ink surface, cream text, the same amber |

## How it is applied in the app

`apps/web/src/index.css` holds the tokens (colour variables, radius, font). Every screen already reads those
variables, so the whole app takes the new palette, rounder shapes and Manrope at once. The font is bundled
(`@fontsource-variable/manrope`), so the desktop app needs no internet for it. Arabic uses the system Arabic font
(Segoe UI, Tahoma) because Manrope has no Arabic glyphs.

Values read straight from the Figma frame are listed above. Values **derived** (muted panel, muted text, border and
the whole dark palette) are marked in `index.css`; they were worked out from the Figma colours with contrast checked
and should be replaced if the designer specifies them.

## Decision (founder, 2026-11-30)

The Figma frames are an *idea*, not a layout to copy: the app keeps its own layout and takes the theme (colours,
shapes, type). Screens are not rebuilt in the CRM layout.

## Revamp done

- Buttons are pills (ink for the main action, amber variant for the one thing to do next, white outlined for the
  rest); inputs and selects are white pills; textareas keep a rounded rectangle.
- Sidebar: no panel or divider, ink (light theme) or cream (dark theme) pill for the current page, the wordmark with
  a short amber underline. The top bar has no rule under it.
- Section menus (Accounts, Inventory, Sales types) are pills with the current one filled.
- Page titles are 30px Medium, bordered panels are white cards, and the dashboard's "Sales today" is the one amber
  card.
- Checked in Arabic (right to left) on the dashboard and Sales: the menu moves to the right, pills mirror, Arabic
  glyphs join correctly (system Arabic font). Found and fixed: the dashboard cheque count had no Arabic plural forms.

## Still to do

- Look at every other screen once in both languages and both themes (tables, entry forms, reports).
- Replace the derived dark colours if the designer gives exact ones.
