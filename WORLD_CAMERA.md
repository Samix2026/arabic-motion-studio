# WORLD_CAMERA.md — one continuous shot (`lib/world.js`)

`lib/motion.js` animates elements inside a scene. `lib/world.js` animates the
**viewer**: all places live on one large world layer and a camera travels
between them, so the video reads as a moving film rather than a deck of cards.
Use it when the story has a geography (a street, a map, a supply chain, a
process the viewer walks through). Do not use it to dress up a list.

## Markup

```html
<section class="clip" data-start="0" data-duration="40">
  <div id="world-view">
    <div class="ms-world-pivot">
      <div class="ms-world">
        <!-- places, positioned in world pixels around 0,0 -->
        <div id="place-shop" style="position:absolute;left:-380px;top:-200px">…</div>
        <div id="place-map"  style="position:absolute;left:-850px;top:1050px">…</div>
      </div>
    </div>
  </div>
  <!-- fixed UI (checklists, chrome) goes here, outside #world-view -->
</section>
<script src="lib/motion.js"></script>
<script src="lib/world.js"></script>
```

`mount` sets the required positioning inline; no stylesheet is needed. The
world point `0,0` sits at `origin` of the view (default centre, `[0.5, 0.5]`).
For 9:16 with captions, a higher origin such as `[0.5, 0.44]` keeps the subject
above the caption band.

## API

All calls add tweens to the composition's one paused timeline at absolute
seconds. Durations are seconds.

| Call | Default | What it does |
|------|---------|--------------|
| `MS.world.mount(tl, view, {x, y, scale, rot, origin})` | pose 0,0,1,0 | Wires the rig and sets the pose at time 0. Call once, first. |
| `MS.world.moveTo(tl, view, at, {x, y, scale, rot, duration, ease})` | 1.1, `power3.inOut` | Glides to a world point. Only the keys you pass move. |
| `MS.world.whipTo(tl, view, at, {...})` | 0.55, `expo.inOut` | Fast move that reads as a cut but keeps continuity. |
| `MS.world.focus(tl, view, at, {target, fill, scale, duration})` | fill 0.8 | Centres a place and fits it to `fill` of the view. |
| `MS.world.dive(tl, view, at, {x, y, peak, duration, toX, toY, toScale})` | peak 4, 0.85 | Zooms hard in; with `toX/toY/toScale` it cuts through to another place at the peak. |
| `MS.world.shake(tl, view, at, {duration, amp})` | 0.32, 12px | Decaying, deterministic shake that ends exactly at rest. |

`focus` measures the target against the mount pose. Keep the mount rotation at
0 when you use `focus`.

## Rules

- Deterministic and seek-safe: no randomness, clocks or async. A shake is a
  fixed sine pattern, not noise.
- One hero visual fills most of the frame and changes every 2 to 3 seconds:
  move the camera or transform the place, do not hold a still card.
- Arabic text inside the world follows `CONTENT_RULES.md` (Alexandria, RTL,
  no tashkeel). The camera has no reading direction of its own; plan routes so
  the story moves right to left when it has a sequence.
- Write the view selector, the time and the duration as literals
  (`MS.world.whipTo(tl, "#world-view", 13.5, {...})`), not variables: the review
  parser (`review/htmlmodel.py`) reads them from the call to count every move as
  motion in the scene where it starts. `mount` is setup, not motion.
- Whips, dives and shakes are discontinuous by design. Validation derives an
  intentional discontinuity for each one (`whip` for whip and dive, `impact`
  for shake, all tracks), so they are not reported as one-frame jumps. Smooth
  moves get no annotation and are checked as usual.
- One camera per scene: a scene moves either the world camera (`MS.world.*`)
  or the scene camera (`MS.camera.*`), never both. The build gate blocks a
  scene that mixes them (`camera_mixed`); frame a place with `focus` or
  `moveTo` instead of a push-in.

## Text safety

The camera carries text across the frame edge, so `lib/world.js` guards it:
text on the world layer fades as it nears the safe margin (or the edge of the
view) and is withheld, hidden, before any of it would cross it. A move never
leaves a cut word on screen; cards, icons and routes keep travelling to the
edge as usual. The fade is a CSS `filter: opacity()` on each element that holds
its own text, so it never fights an opacity tween, and it is recomputed on
every timeline render. Mount options: `textMargin` (default the template
margin, 100/1920 of the view width, plus 8 px), `textFade` (24 px), and
`fadeText: false` to turn it off.

The production trace follows every element on the world layer (schema 4), so
post-render text safety attributes margin ink there as it does elsewhere.

- Size text boxes to the words (`white-space: nowrap`, no full-width
  `left: 0; right: 0`), so the margin is measured on glyphs, not on the card.
- When captions sit in a panel, end `#world-view` above the panel (give it an
  explicit height) instead of laying the panel over the world: world text then
  fades at the panel's edge instead of sliding under it.

Example: `templates/tech-news-ar/examples/world-camera-demo` (one 18 s shot,
four places, every move type; passes validation and post-render QA).

## Credit

The camera design follows ExplainerStage in video-explainer by Peter Yang
(MIT). The code here is original. See `NOTICE`.
