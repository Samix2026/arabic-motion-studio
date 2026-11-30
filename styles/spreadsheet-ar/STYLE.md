# spreadsheet-ar — Spreadsheet Film (Arabic, RTL)

A whole short video inside one drawn spreadsheet. The numbers are the story: a
business owner sees a sheet they already know, types into it, and the sheet
answers. The hook is the answer, shown first.

Use it for: margins, costs, cash flow, pricing, break-even, commissions, any
"where did the money go" story for a small business.
Do not use it for: trends over many years (use `datastory-ar`), people, places,
products, or anything without arithmetic.

The engine (`starter/lib/sheet.js`) is fixed. A video changes only the story JSON
in `index.html` (`<script type="application/json" id="ms-style-story">`).

## 1. Essence

- **One sheet, one file.** Title bar, toolbar, name box, formula bar, column
  letters, row numbers, sheet tabs and status bar stay on screen the whole time.
  The shell never zooms; only the sheet does.
- **Right to left.** Column A is on the right, row numbers on the right, the
  fill handle sits at the bottom-left of the selected cell. Labels align right;
  numbers and formulas read left to right, as in a real Arabic spreadsheet.
- **The formula bar speaks.** Each beat starts by typing into a cell; Enter
  drops the value, the cell pops and flashes once.
- **The selected cell is the hero.** It hops cell by cell and leads the eye.
- **The answer first.** Frame 0 shows the result that matters (the cold open),
  then a fast rewind and the build that explains it.

Not a dashboard, not a slide with a table, not a screen recording of a real
product. The shell is generic: no product name, logo or brand colours.

## 2. Materials

- White cells, light grey grid, warm grey shell.
- Merged cells are the layout: the title, results and the end card are merged
  ranges with a border, never floating text.
- No gradients, glows, shadows or blur. The only "light" is the white flash of
  a cell whose value just landed.
- The camera is clamped: the sheet never scrolls past column A or above row 1.

## 3. Colour

Colour means a rule fired, and each colour keeps one meaning for the whole video:

| Token | Meaning |
|---|---|
| `good` | money in (sales, revenue) |
| `cost` | money out |
| `sum` | a total |
| `hero` | the result the video is about |
| `red` (rule `alert`) | the culprit, turned on only after the result is known |
| `blue` / `red` boxes | ranges referenced by the formula being typed |
| `scale` | the payoff: bands radiating from the hero cell over the empty sheet |

The payoff scale paints once, after the argument is made. Until then the sheet
stays white.

## 4. Type and captions

- Alexandria only (bundled). Cell text 30 world px; at the minimum reading zoom
  1.3 it is 39 px on a 1080-wide frame, the phone-scale floor (14 px on a
  390 px phone). The checker enforces it for every edit.
- Captions are a cell comment: pale yellow note, ink border, red corner,
  one line, 42 px, docked above the sheet tabs.
- Formulas use real syntax (`=SUM(B6:B10)`, `=B3-B11`). Write values without
  separators in `input` and with separators in `shown`.
- No tashkeel (`CONTENT_RULES.md`).

## 5. Motion

- Typing is even within a cell, about 0.3–1.0 s per entry; the caret blinks.
- Enter is a hard state change: value pops 30 %, cell flashes white for 0.12 s.
- The camera moves with ease-in-out and interpolates 1/zoom so pushes feel
  like a dolly.
- The cold open holds the answer, then rewinds (cells un-type in reverse)
  into the empty sheet in about 0.4 s.

## 6. Camera

| Move | Use |
|---|---|
| Close on the hero cell | the cold open; a result that must land |
| Hold the working range (zoom ≥ 1.3) | typing a block of inputs |
| Push in on one row | the culprit (`alert` rule) |
| Pull out past the data | the payoff and the end card |

Keep every edit at zoom ≥ 1.3 so values stay readable on a phone. Cell text the
camera pushes toward the edge fades and is withheld before it reaches the safe
margin (`lib/canvas-text.js`): at zoom 1.6, columns A and B both stay inside,
at 1.75 column B's values would not.

## 7. Sound

Silent by default (`AUDIO_DESIGN.md` §0). If audio is requested: soft key
clicks while typing, one Enter tick per result, a low thud for the `alert`
rule, nothing during the payoff paint.

## 8. Native moves

- **Answer first, then the sheet that proves it.**
- **Total that hides the problem**: the inputs look normal, the sum looks
  normal, the result does not.
- **The culprit turns red** only after the result is known.
- **One ratio as the punchline** (`=B9/B13` → 533 %).
- **The sheet becomes the end card**: merged range over the painted payoff.

## 9. Pitfalls

- A number on screen that the arithmetic does not support. The checker
  recomputes every formula from the typed inputs and fails on a mismatch.
- Illustrative numbers presented as real. Say "مثال افتراضي" in the title cell
  when the numbers are not a client's or a source's.
- Long labels clipped by the next column: shorten the label or widen column A.
- More than one idea per video. One result, one culprit.
- Zooming out while typing: values drop below the phone floor.

## 10. Story

```json
{
  "style": "spreadsheet-ar",
  "duration": 31,
  "file_name": "تحليل_المطعم.xlsx",
  "tabs": ["الشهر الحالي", "السنة"],
  "cold_open": { "until": 2.4, "rewind": 0.4, "state_at": 23.8,
                 "camera": [0, 1085, 1.6], "caption": "hook line" },
  "edits": [ { "t": 4.7, "ref": "B3", "input": "300000", "shown": "300,000",
               "kind": "good|cost|sum|hero|head|title", "dur": 0.6,
               "merge": 2, "refs": [["B6:B10", "blue"]] } ],
  "rules": [ { "t": 19.2, "cells": ["A9", "B9"], "style": "alert" } ],
  "captions": [ [t0, t1, "text"] ],
  "camera": [ [t, x, y, zoom] ],
  "payoff": { "t": 24.6, "from": "B16" },
  "end_card": { "t": 26.2, "range": "A20:G27", "lines": [["text", "ink"]], "handle": "@your_handle" }
}
```

- Times are absolute seconds. Edits start after `cold_open.until`.
- `state_at` is a time when the answer is on the sheet; the cold open shows
  that state.
- `columns`, `row_height`, `cell_px`, `palette` and `caption_px` are optional
  overrides.
- The handle is `@your_handle` in the starter; use `user_identity.x_handle`.

## 11. Checks

```bash
python3 styles/cli.py check videos/<slug>     # arithmetic, readability, hook, timing
npx hyperframes@0.8.35 lint videos/<slug>      # 0 errors, 0 warnings
```

Then the usual gates in `VIDEO_WORKFLOW.md`. Do not put `dir="rtl"` on
`<html>`: HyperFrames renders a blank video. RTL is handled inside the engine.
