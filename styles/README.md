# styles/

Visual styles: a whole video drawn by one fixed canvas engine from a story
JSON. A template (`templates/`) is a genre of content built from scene
grammars; a style is a visual medium with its own rules. A video uses one or
the other.

| Style | Arabic name | Use it for | Needs |
|---|---|---|---|
| [`spreadsheet-ar`](spreadsheet-ar/STYLE.md) | فيلم الجدول | a small business's numbers: margin, costs, cash flow, pricing, commissions | — |
| [`datastory-ar`](datastory-ar/STYLE.md) | قصص البيانات | a trend in real public data: employment, Saudization, prices, sectors | a dataset with a source and a redistribution licence |

## Use

```bash
python3 styles/cli.py list
python3 styles/cli.py init spreadsheet-ar videos/<slug>   # copy the starter
# edit the story JSON in videos/<slug>/index.html (and data/ for datastory-ar)
python3 styles/cli.py check videos/<slug>                 # must print "ok": true
```

Then the normal gates and render from `VIDEO_WORKFLOW.md` (lint, fonts,
`studio/cli.py production`).

## Contract

Every style:

- is portrait 1080×1920, silent by default, Alexandria as the primary family;
- shows its answer at frame 0 (`cold_open`), then rewinds and builds;
- keeps on-screen text at or above the phone floor (39 px on a 1080-wide
  frame, 14 px on a 390 px phone) wherever it must be read;
- draws deterministically from time alone, and follows HyperFrames seeks
  through the `hf-seek` event (the render path) and the paused GSAP timeline
  registered on `window.__timelines["main"]` (preview);
- draws every piece of text through `lib/canvas-text.js` (a byte-identical copy
  of `styles/lib/canvas-text.js`, loaded before the engine): story text never
  touches the safe margin (camera-moved text fades and is withheld before it
  would cross it; screen-space text is fitted inside it), and each item drawn
  is published to the production trace so post-render text safety attributes
  canvas text exactly as it does DOM text. The drawn interface of a simulated
  window (title bar, row numbers, status bar) is declared `chrome`, never story
  text;
- has `STYLE.md` with the eleven sections the checker requires, `style.json`,
  and a starter that passes `styles/cli.py check` and `hyperframes lint` with
  0 errors and 0 warnings.

`styles/cli.py check` proves what a render cannot: every formula result
follows from its inputs (`spreadsheet-ar`); every number in a note or caption
comes from the dataset, and the dataset has a source and a licence
(`datastory-ar`); the engine and `lib/canvas-text.js` are the shared,
unmodified ones. `styles/cli.py init` also copies `storyboard.md`, whose
visual-story placeholders the production build gate requires you to fill.

Do not put `dir="rtl"` on `<html>` in a style project: HyperFrames renders a
blank video. RTL is handled inside the engines.

The idea of a library of code-drawn visual styles comes from
[lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar). No text,
code or assets were taken from it; these styles are written for Arabic and for
this toolkit.
