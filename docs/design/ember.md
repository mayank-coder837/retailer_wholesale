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

## Not done yet

- Screen layouts in the Ember style (header with the "today" pill, icon rail navigation, big-number rows, amber
  highlight card). Needs the designer's screens for SmartBiz, or a decision to adapt the CRM frames.
- A pass over every screen for the new radius (some tables and forms were drawn for a 10px radius).
- Arabic (right-to-left) check of the icon rail and pills.
