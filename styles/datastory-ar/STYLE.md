# datastory-ar — Data Storytelling (Arabic)

One chart on one sheet of paper tells the story. Real data lands mark by mark,
handwritten notes are pinned to real values, and the camera moves over the
chart. The hook is the finding, shown first.

Use it for: change over time in employment, Saudization, prices, sectors,
investment, any question a public dataset can answer.
Do not use it for: illustrative or invented numbers (use `spreadsheet-ar` and
label them), single statistics (a `big_number` scene is enough), or data
without a source and a licence.

The engine (`starter/lib/datastory.js`) is fixed. A video changes the story JSON
in `index.html` and the files in `data/`.

## 1. Essence

- **The chart is the video.** Every mark is a real value; every movement is a
  chart operation (axes grow, a mark lands, a band highlights, the camera
  pulls back).
- **Real data, traceable.** `data/series.json` holds the values exactly as
  retrieved; `data/source.json` names the publisher, indicator, URL, licence,
  retrieval date and any caveat. The source line is on screen for the whole
  video.
- **Numbers come from the data.** Notes and captions use placeholders
  (`{v:2021}`, `{v1:2021}`, `{d:2017:2021}`); the engine fills them from the
  series. A typed percentage is a checker error.
- **The finding first.** Frame 0 shows the finished chart and the hook caption;
  a fast rewind removes the marks, then the build tells how it happened.
- **No performer.** There is no pencil or hand: it carried no meaning. The
  newest mark carries its own value label instead.

Not a dashboard (one idea), not a slide (no bullet text), never decoration.

## 2. Materials

- Warm paper (`#f6f1e7`) with faint fibre, dashed value grid, ink baseline.
- Marks: small paper-filled dots with an ink ring; emphasised marks are larger
  and filled with the emphasis colour; landing marks pop and ripple once.
- Notes: Aref Ruqaa (bundled, SIL OFL 1.1), revealed right to left, with a
  curved leader and an un-closed ring around the mark. Ruqaa is used for notes
  only; Alexandria stays the primary family.

## 3. Colour

- Ink for the series, the axes and neutral notes.
- `blue` for context notes (the past, the baseline).
- `red` for the change the video is about (emphasis segment and its note).
- `band` highlights the period of the change once it has been drawn.
- Honesty beats drama: never stretch the y axis to make a change look larger.
  Start at zero unless the unit makes zero meaningless, and say so.

## 4. Type and captions

- Headline (world space, Alexandria 800) above the plot, with a subtitle that
  defines the measure and its unit. It fades when the camera is close.
- Time runs left to right (the convention of Saudi financial media); values sit
  on the right, next to the newest data.
- Tick labels 34 world px, notes 44 world px: both stay at or above the
  39 px phone floor at the full-view zoom (≥ 1.15). The checker enforces it.
- Caption band at the bottom: hairline rule, the year range drawn so far, one
  or two lines at 44 px, the source line at 26 px.
- Inside Arabic sentences the percent sign shows on the left of the number
  (`%34`), the usual bidi result for Arabic text; tick labels show `34%`.
- No tashkeel (`CONTENT_RULES.md`).

## 5. Motion

- The rhythm of the data is the rhythm of the video: slow, even landings for a
  slow period; a pause before the turn; accelerating landings for the change;
  slower again for a plateau.
- Notes appear after the mark they point to has landed.
- The cold open rewinds the marks in reverse order in about 0.5 s.

## 6. Camera

| Move | Use |
|---|---|
| Full view | the cold open; the verdict |
| Track the newest mark (zoom ~1.55) | a long, slow period |
| Push in (zoom ~1.75) | the change |
| Pull back to full view | context after the change |

A note, tick or label the camera pushes toward the edge fades and is withheld
before it reaches the safe margin (`lib/canvas-text.js`); frame the shot so the
words that matter stay inside. The full view at zoom 1.15 fits the whole chart
inside the margin.

## 7. Sound

Silent by default (`AUDIO_DESIGN.md` §0). If audio is requested: one soft tick
per mark, pitch rising with the value; silence for the pause before the turn.

## 8. Native moves

- **Slow, then sudden**: a long flat period, a pause, a steep segment.
- **The dip before the jump**: show it; it makes the jump honest.
- **The plateau after**: say where it settled, not only how high it went.
- **The question to the viewer** as the last caption.

## 9. Pitfalls

- A figure typed into a caption that drifts from the data. Use placeholders.
- Modelled or estimated data presented as a count. Put the caveat from
  `source.json` in the subtitle or the source line when it matters.
- Data without a licence that allows redistribution. Do not commit it; do not
  render it.
- A y axis that does not start at zero without saying so.
- More than one series. One line, one story.

## 10. Story

```json
{
  "style": "datastory-ar",
  "duration": 29,
  "data": "data/series.json",
  "source": "data/source.json",
  "headline": ["line 1", "line 2"],
  "subtitle": "what is measured, unit",
  "axis": { "x": [1990, 2025], "y": [0, 40], "unit": "%", "y_ticks": [10, 20, 30, 40], "x_ticks": [1990, 2000] },
  "series": [[1990, 15.024]],
  "marks": [ { "from": 1990, "to": 2016, "start": 4.6, "step": 0.24 },
             { "from": 2018, "to": 2021, "at": [12.9, 13.6, 14.15, 14.6] } ],
  "emphasis": { "from": 2018, "to": 2021, "color": "red" },
  "band": { "from": 2017, "to": 2021, "t": 14.9 },
  "notes": [ { "year": 2021, "t": 15.1, "text": "من {v:2017}% إلى {v:2021}%", "color": "red", "dx": -130, "dy": -150 } ],
  "cold_open": { "until": 2.6, "rewind": 0.5, "state_at": 20.5, "camera": [525, 900, 1.15], "caption": "hook with {d:2017:2021}" },
  "captions": [ [t0, t1, "text, \n for a second line"] ],
  "camera": [ [t, x, y, zoom] ],
  "source_line": "المصدر: ...",
  "handle": "@your_handle", "handle_at": 24.0
}
```

- `series` in the story must equal `data/series.json` (the checker compares
  them). Keep `series.json` exactly as retrieved; round only on screen.
- Every year in `series` needs a landing time from `marks`.

## 11. Checks

```bash
python3 styles/cli.py check videos/<slug>     # source, licence, placeholders, readability, hook
npx hyperframes@0.8.35 lint videos/<slug>      # 0 errors, 0 warnings
```

Record the dataset in the project's `sources.md` (`ASSET_POLICY.md`). Do not put
`dir="rtl"` on `<html>`: HyperFrames renders a blank video.
