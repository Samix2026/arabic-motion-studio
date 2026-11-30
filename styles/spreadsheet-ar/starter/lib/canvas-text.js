/* Motion Studio: canvas text contract (shared by every canvas style engine).
 *
 * A canvas engine draws its text through MSCanvasText so that:
 *  1. text never touches the safe margin: a text item fades as it nears the
 *     margin and is not drawn at all once any part of it would cross it, so a
 *     camera move can never leave a cut word on screen;
 *  2. the production trace can see what was drawn: after each render the frame's
 *     items (id, kind, box in canvas pixels, alpha) are published on the canvas,
 *     and studio/hf_trace.mjs reads them, so post-render text-safety QA can
 *     attribute margin ink to canvas text exactly as it does for DOM text.
 *
 * Kinds: "text" (story text: captions, notes, labels, cell values),
 * "chrome" (the drawn interface of a simulated application window: title bar,
 * row numbers, status bar; never story text), "shape" (non-text marks).
 * Only "text" is faded at the margin. Byte-identical copies live in each
 * style's starter/lib; styles/check.py enforces that.
 */
(function () {
  "use strict";
  const LAYERS = (window.__msCanvasLayers = window.__msCanvasLayers || []);

  function create(canvas, opts) {
    const o = Object.assign({ margin: 64, fade: 24 }, opts || {});
    const W = canvas.width, H = canvas.height;
    let items = [];
    if (LAYERS.indexOf(canvas) < 0) LAYERS.push(canvas);

    // axis-aligned box of a local rect under the context's current transform
    function devBox(g, x0, y0, x1, y1) {
      const m = g.getTransform(), xs = [], ys = [];
      for (const [x, y] of [[x0, y0], [x1, y0], [x0, y1], [x1, y1]]) {
        xs.push(m.a * x + m.c * y + m.e); ys.push(m.b * x + m.d * y + m.f);
      }
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    }
    function inter(a, b) {
      const r = [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
      return r[2] > r[0] && r[3] > r[1] ? r : null;
    }
    // 1 well inside the safe zone, 0 at or beyond the margin (horizontal sides).
    // Still text (laid out in screen space, not moved by a camera) is not faded:
    // it is either inside the margin or withheld.
    function edgeFactor(b, still) {
      const d = Math.min(b[0] - o.margin, W - o.margin - b[2]);
      if (still) return d >= -0.5 ? 1 : 0;
      return d <= 0 ? 0 : Math.min(1, d / o.fade);
    }

    /* Measured box of `str` drawn at (x, y) with the context's current font,
     * alignment, direction and baseline, in canvas pixels. */
    function measure(g, str, x, y) {
      const m = g.measureText(str);
      return devBox(g, x - m.actualBoundingBoxLeft, y - m.actualBoundingBoxAscent,
        x + m.actualBoundingBoxRight, y + m.actualBoundingBoxDescent);
    }

    /* Draw text and record it. o2: {kind, paint, clip: [x0,y0,x1,y1] (canvas px),
     * still: true for screen-space text (no fade; withheld if it crosses the margin)}.
     * Returns the alpha it was drawn with (0 = withheld at the margin). */
    function text(g, id, str, x, y, o2) {
      const opt = o2 || {}, kind = opt.kind || "text";
      if (!str) return 0;
      const full = measure(g, str, x, y);
      // the margin rule judges the whole text, so a reveal in progress does not
      // flicker; the recorded box is only what is actually visible
      const k = kind === "text" ? edgeFactor(full, opt.still) : 1;
      const box = opt.clip ? inter(full, opt.clip) : full;
      if (!box) return 0;
      const alpha = g.globalAlpha * k;
      if (alpha <= 0.001) return 0;
      const keep = g.globalAlpha;
      g.globalAlpha = alpha; g.fillText(str, x, y); g.globalAlpha = keep;
      items.push([id, kind, opt.paint ? 1 : 0, box[0], box[1], box[2] - box[0], box[3] - box[1], alpha]);
      return alpha;
    }

    /* Largest font px <= px at which `str` fits in `width` (screen-space captions). */
    function fitPx(g, str, px, width, setFont) {
      setFont(px); const w = g.measureText(str).width;
      if (w <= width) return px;
      const p = Math.floor(px * width / w); setFont(p); return p;
    }

    /* Record a non-text region (kind "shape" or "chrome") in canvas pixels. */
    function region(id, kind, x0, y0, x1, y1, alpha) {
      items.push([id, kind, 0, x0, y0, x1 - x0, y1 - y0, alpha == null ? 1 : alpha]);
    }

    return {
      text, measure, fitPx, region,
      safe: { left: o.margin, right: W - o.margin, width: W - 2 * o.margin },
      begin() { items = []; },
      publish() { canvas.__msItems = items; },
      items: () => items,
    };
  }
  window.MSCanvasText = { create };
})();
