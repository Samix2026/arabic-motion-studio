# VISUAL_DIRECTION.md — cinematic editorial style for social shorts

The visual standard for `social-short` videos: **principles and measurements**, not
scenes, footage, subject or palette. Every video derives its own shots from its own
subject. Colours below are publisher tokens (`--pub-*`, from the publisher profile),
never fixed values.

Ranks below `VIDEO_WORKFLOW.md`, the brand profile and this folder's `README.md` /
`CONTENT_RULES.md`: it never overrides safe zones, the publisher font, the verified
palette, the Hook Gate, asset licensing or the evidence rules.

**Numbers here are guidelines, not gates**: the footage share, shot
lengths, type sizes and motion values describe the target look. Every shot must serve the
narration; when a measurement and the narration disagree, the narration wins.

## 1. The idea in one line

Real, well-lit footage of the subject carries every beat; one short, large headline
on a panel in the publisher's primary colour names what the beat means; the publisher identity stays constant and
quiet. Graphics appear only where footage cannot show the idea.

## 2. Shots

- **Footage-first.** Aim for most of the running time on footage (≈ 80% as a guide). A constructed
  graphic gets one beat at most, and only for something footage cannot show
  (a comparison, a ranking, a method, a matrix).
- **One meaningful action per shot**: hands working, a person reacting, an object in
  use, a place changing. No static stock poses, no empty "business" b-roll.
- **Shot length follows the narration**, cut on word or sentence boundaries:
  typically 2–5 s; never hold a shot past its spoken idea.
- **Variety of scale**: alternate wide (place, person) and close (hands, object,
  face) so consecutive shots never repeat the same framing.
- **Continuity**: prefer several shots from one shoot or one location over unrelated
  clips; when mixing sources, match light direction, time of day and colour.
- **Native vertical** (1080×1920) footage first. A landscape clip is acceptable only
  at ≥ 2160 px height or when the 9:16 crop keeps the action whole.

## 3. Light and colour

- Motivated, controlled light with depth: practical lamps, window light, evening
  interiors; separation between subject and background; shallow depth of field.
- One grade for the whole film (warmth, contrast and black level matched across
  clips). Do not grade individual shots in different directions.
- The brand palette lives in the graphics (panels, tabs, the one highlight accent), never
  as a colour wash over footage.
- Avoid: flat overhead office light, pure-white sets, stock-looking high-key shots,
  visible third-party brands or signage, foreign banknotes.

## 4. Typography and panels

| Element | Specification (1080×1920) |
|---|---|
| Headline | publisher font, 600, 88–100 px, white (or `--pub-dark-text`), 1–2 lines, ≤ 4 words per line; MSA; one idea per shot |
| Headline panel | solid `--pub-primary`, `--pub-radius`, no shadow, padding ≈ 28/40 px; right edge on the right safe inset (RTL) |
| Highlight accent | one rule (6–8 px) in `--pub-highlight-color` on the panel's right edge, the single highlight element of the frame |
| Kicker tab (optional) | a tab above the panel in a supporting palette colour, 30–34 px text (e.g. a step or item number) |
| Vertical position | top band of the safe zone (y ≈ 300–600); never over the subject's face or action |
| Handle | the publisher handle, small, inside the safe zone, readable (contrast ≥ 3:1) on every shot |
| Running subtitles | off by default — the headline carries the beat for muted viewing; publish an SRT from the recording as platform captions. On when the brief asks for burned-in subtitles. |

Text never floats loose over footage: it sits on its panel. One headline per shot;
a second panel only for a kicker or the CTA.

## 5. Motion

- **Within shots**: natural camera movement in the footage, plus at most a slow
  push-in (scale 1.00 → 1.05 over the shot). No decorative zooms, spins or bounces.
- **Between shots**: straight cuts on the narration; a short dissolve (≤ 0.3 s) only
  between two shots of the same place.
- **Panels**: enter with the shot or on the spoken word, short slide from the right
  (RTL, ≈ 8 px, so text and glyph overhang stay inside the right safe inset) with opacity, 0.3–0.4 s, brand ease `cubic-bezier(.12,.23,.5,1)`;
  leave on the cut.
- **The hook** is footage plus one panel at frame 0 — not a crowd of elements.

## 6. The one constructed beat

When a beat needs a graphic (method, comparison, ranking), it gets a full `--pub-dark-background` field,
large type, the same panel language, and builds in sync with the words. It shows
structure, never invented data: no values unless sourced; illustrative shapes are
labelled «مثال توضيحي».

## 7. The close

The payoff line on a panel over a final footage shot; the CTA, the logo (white
lockup on a uniform dark panel) and the handle arrive with the last
spoken phrase. No separate end card.

## 8. Review checklist (editorial, human)

- Footage carries most of the film; every shot has an action that belongs to the subject and serves the narration.
- One grade; light feels motivated; no high-key stock look.
- Every headline ≤ 4 words per line, readable on a phone at arm's length.
- No frame has more than: footage + one headline panel (+ kicker) + handle.
- One highlight element per frame.
- Nothing copied from a reference video: its footage, scenes, subject or wording.

## 9. Generated stills and clips

When the user asks for or approves them, generated stills and clips may fill a shot.
All text is an HTML layer placed in cards over them, never typed directly on footage.

## 10. Rhythm and motion rules

1. **Irregular cadence:** visual interrupts every 1.5–3 s at irregular intervals;
   never a fixed metronome grid. Give the most important beat a double hold. The
   storyboard lists every beat time.
2. **One primary move per beat:** either camera or object, not both; leave
   0.2–0.3 s between big moves.
3. **Seeded variation:** repeated elements (fly-ins, cards) vary path angle,
   distance, rotation and scale from a fixed seed per item; no two identical paths.
4. **Reveal on one strongest hit:** the key reveal lands on a single strong SFX,
   followed by a hold of ≥ 1.2 s; no two impacts within 0.6 s of each other.
5. **Reading dwell:** a one-line card stays readable ≥ 1.5–2 s, a two-line card
   ≥ 2.5 s; no motion across the text during its dwell.
6. **Single numeric source:** every number shown is derived from one data array
   in the composition (values, remainders, bar widths); use
   `font-variant-numeric: tabular-nums` for counters; no number typed twice by hand.

Rules 1–6 adapted from iart-ai/motion-skills (MIT) as guidance; no code copied.
