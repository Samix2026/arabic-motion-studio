/* Motion Studio style: datastory-ar (Data Storytelling, Arabic).
 *
 * One chart on one sheet of paper tells the story: marks land one by one, notes are
 * pinned to real values, the camera moves over the chart. Every number shown in a
 * note or caption comes from the series through placeholders, never typed by hand:
 *   {v:YEAR}       value at YEAR, 0 decimals      {v1:YEAR}  1 decimal
 *   {d:Y1:Y2}      change from Y1 to Y2, 0 decimals (points, same unit as the series)
 * Deterministic: MSDataStory.render(t) draws the frame at t seconds.
 * Text goes through MSCanvasText (lib/canvas-text.js, loaded first): it stays out of
 * the safe margin and is published to the production trace for text-safety QA.
 */
(function () {
  "use strict";
  const DEF = {
    font: "Alexandria", note_font: "Aref Ruqaa",
    palette: { paper: "#f6f1e7", ink: "#1d1b19", grid: "#ddd5c6", soft: "#8f8778", blue: "#2c5aa0",
      red: "#d8392b", hero: "#e8743b", band: "rgba(232,116,59,0.12)", fibre: "120,100,70" },
    plot: [180, 640, 810, 1260],         // world x0, y0, x1, y1 (wide shot fits the safe zone)
    caption_px: 44, note_px: 44, tick_px: 34, mark_px: 6,
  };
  const ease = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
  const lerp = (a, b, u) => a + (b - a) * u;

  function fill(text, val) {
    return String(text).replace(/\{(v1?|d):(\d{4})(?::(\d{4}))?\}/g, (m, kind, a, b) => {
      if (kind === "d") return String(Math.round(val[+b] - val[+a]));
      return kind === "v1" ? val[+a].toFixed(1) : String(Math.round(val[+a]));
    });
  }

  function create(canvas, story) {
    const W = canvas.width, H = canvas.height, g = canvas.getContext("2d");
    const T = window.MSCanvasText.create(canvas, { margin: story.safe_margin || 64 });
    const L = T.safe.left, R = T.safe.right, ST = { still: true };
    const P = Object.assign({}, DEF.palette, story.palette || {});
    const F = story.font || DEF.font, NF = story.note_font || DEF.note_font;
    const D = story.series.slice().sort((a, b) => a[0] - b[0]);
    const val = Object.fromEntries(D);
    const [PX0, PY0, PX1, PY1] = story.plot || DEF.plot;
    const ax = story.axis, [Y0, Y1] = ax.x, [V0, V1] = ax.y;
    const wx = (y) => PX0 + (y - Y0) / (Y1 - Y0) * (PX1 - PX0);
    const wy = (v) => PY1 - (v - V0) / (V1 - V0) * (PY1 - PY0);
    const unit = ax.unit || "";
    const tickPx = story.tick_px || DEF.tick_px, notePx = story.note_px || DEF.note_px, capPx = story.caption_px || DEF.caption_px;

    // when each mark lands
    const land = {};
    for (const seg of story.marks) {
      const ys = D.map((d) => d[0]).filter((y) => y >= seg.from && y <= seg.to);
      ys.forEach((y, i) => { land[y] = seg.at ? seg.at[i] : seg.start + i * (seg.step || 0); });
    }
    const emph = story.emphasis || null;
    const isEmph = (y) => emph && y >= emph.from && y <= emph.to;
    const lastLand = Math.max(...Object.values(land));
    const cold = story.cold_open || null;

    function camAt(t) {
      const keys = story.camera; let i = 0; while (i < keys.length - 2 && t > keys[i + 1][0]) i++;
      const [t0, x0, y0, z0] = keys[i], [t1, x1, y1, z1] = keys[Math.min(i + 1, keys.length - 1)];
      const u = t1 > t0 ? ease((t - t0) / (t1 - t0)) : 1;
      return { x: lerp(x0, x1, u), y: lerp(y0, y1, u), z: 1 / lerp(1 / z0, 1 / z1, u) };
    }
    let K; const S = (x, y) => [W / 2 + (x - K.x) * K.z, H / 2 + (y - K.y) * K.z];
    const fib = []; { let s = 7; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;
      for (let i = 0; i < 900; i++) fib.push([r() * 1400 - 160, r() * 2200 - 140, r() * 14 + 3, r() * 3.1, r() * 0.05 + 0.02]); }
    const font = (px, w, fam) => { g.font = (w || 400) + " " + px + "px " + (fam || F); };

    function render(t) {
      // cold open: the finished chart and the hook first, then a fast rewind into the build
      let st = t;
      if (cold && t < cold.until) {
        const rw = cold.rewind || 0.5, r0 = cold.until - rw;
        st = t < r0 ? cold.state_at : lerp(cold.state_at, cold.until, ease((t - r0) / rw));
        const a = { x: cold.camera[0], y: cold.camera[1], z: cold.camera[2] }, b = camAt(cold.until);
        const u = t < r0 ? 0 : ease((t - r0) / rw);
        K = { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), z: 1 / lerp(1 / a.z, 1 / b.z, u) };
      } else K = camAt(t);

      T.begin(); g.setTransform(1, 0, 0, 1, 0, 0); g.direction = "rtl"; g.textBaseline = "middle";
      g.fillStyle = P.paper; g.fillRect(0, 0, W, H);
      for (const [x, y, l, a, o] of fib) { const [sx, sy] = S(x, y); g.strokeStyle = "rgba(" + P.fibre + "," + o + ")"; g.lineWidth = 1;
        g.beginPath(); g.moveTo(sx, sy); g.lineTo(sx + Math.cos(a) * l * K.z, sy + Math.sin(a) * l * K.z); g.stroke(); }

      // headline in world space; it gives way when the camera is close
      g.globalAlpha = Math.max(0, Math.min(1, (1.4 - K.z) / 0.15));
      if (g.globalAlpha > 0) { const [x, y] = S((PX0 + PX1) / 2, PY0 - 280); g.fillStyle = P.ink; g.textAlign = "center";
        font(46 * K.z, 800); (story.headline || []).forEach((l, i, arr) => T.text(g, "headline:" + i, l, x, y + (i - (arr.length - 1) / 2) * 68 * K.z));
        if (story.subtitle) { font(30 * K.z, 400); g.fillStyle = P.soft; T.text(g, "subtitle", story.subtitle, x, y + 110 * K.z); } }
      g.globalAlpha = 1;

      // axes grow out of the first mark (values on the right, time left to right)
      const ag = ease((st - (story.axes_at != null ? story.axes_at : 0.6)) / 1.2);
      for (const v of ax.y_ticks) { const [xa, ya] = S(PX0, wy(v)), [xb] = S(lerp(PX0, PX1, ag), wy(v));
        g.strokeStyle = P.grid; g.lineWidth = 1.2; g.setLineDash([4, 6]); g.beginPath(); g.moveTo(xa, ya); g.lineTo(xb, ya); g.stroke(); g.setLineDash([]);
        T.region("grid:" + v, "shape", Math.min(xa, xb), ya - 2, Math.max(xa, xb), ya + 2);
        if (ag > 0.95) { g.fillStyle = P.soft; font(tickPx * K.z, 500); g.textAlign = "left"; g.direction = "ltr";
          T.text(g, "ytick:" + v, v + unit, xb + 14 * K.z, ya); g.direction = "rtl"; } }
      { const [xa, ya] = S(PX0, PY1), [xb] = S(lerp(PX0, PX1, ag), PY1); g.strokeStyle = P.ink; g.lineWidth = 2;
        g.beginPath(); g.moveTo(xa, ya); g.lineTo(xb, ya); g.stroke(); T.region("baseline", "shape", Math.min(xa, xb), ya - 2, Math.max(xa, xb), ya + 2); g.fillStyle = P.soft; font(tickPx * K.z, 500); g.textAlign = "center";
        for (const y of ax.x_ticks) { if (wx(y) > lerp(PX0, PX1, ag) + 1) continue; const [x] = S(wx(y), PY1); T.text(g, "xtick:" + y, String(y), x, ya + 34 * K.z); } }

      // highlight band
      const band = story.band;
      if (band && st > band.t) { const u = ease((st - band.t) / 0.5), [xa, ya] = S(wx(band.from) - 8, PY0), [xb, yb] = S(lerp(wx(band.from) - 8, wx(band.to) + 8, u), PY1);
        g.fillStyle = P.band; g.fillRect(xa, ya, xb - xa, yb - ya); T.region("band", "shape", Math.min(xa, xb), ya, Math.max(xa, xb), yb); }

      // series
      const landed = D.filter(([y]) => st >= land[y]);
      g.lineWidth = 3 * K.z; g.lineJoin = "round";
      for (let i = 1; i < landed.length; i++) { const [y0, v0] = landed[i - 1], [y1, v1] = landed[i];
        const u = ease((st - land[y1]) / 0.12), [x0, yy0] = S(wx(y0), wy(v0)), [x1, yy1] = S(wx(y1), wy(v1));
        g.strokeStyle = isEmph(y1) ? P[emph.color] || emph.color : P.ink;
        g.beginPath(); g.moveTo(x0, yy0); g.lineTo(lerp(x0, x1, u), lerp(yy0, yy1, u)); g.stroke();
        const lw = 3 * K.z; T.region("line:" + y1, "shape", Math.min(x0, x1) - lw, Math.min(yy0, yy1) - lw, Math.max(x0, x1) + lw, Math.max(yy0, yy1) + lw); }
      for (const [y, v] of landed) { const a = st - land[y], [x, yy] = S(wx(y), wy(v)), big = isEmph(y);
        const pop = a < 0.18 ? 1 + 0.6 * (1 - a / 0.18) : 1, r = (big ? 9 : DEF.mark_px) * K.z * pop;
        if (a < 0.45 && (big || y % 5 === 0)) { g.strokeStyle = "rgba(29,27,25," + 0.5 * (1 - a / 0.45) + ")"; g.lineWidth = 1.5;
          g.beginPath(); g.arc(x, yy, r + a * 70 * K.z, 0, 7); g.stroke(); }
        g.fillStyle = big ? P[emph.color] || emph.color : P.paper; g.strokeStyle = P.ink; g.lineWidth = 2 * K.z;
        g.beginPath(); g.arc(x, yy, r, 0, 7); g.fill(); g.stroke();
        const rr = Math.max(r, a < 0.45 && (big || y % 5 === 0) ? r + a * 70 * K.z : 0) + 3; T.region("mark:" + y, "shape", x - rr, yy - rr, x + rr, yy + rr); }

      // value label riding with the newest mark while the series is being drawn
      const last = landed[landed.length - 1];
      if (last && st < lastLand + 0.8 && (!cold || t >= cold.until)) { const [x, y] = S(wx(last[0]), wy(last[1]));
        g.fillStyle = P.ink; font(30 * K.z, 700); g.textAlign = "center"; g.direction = "ltr";
        T.text(g, "value", last[1].toFixed(1) + unit, x, y - 38 * K.z); g.direction = "rtl"; }

      // pinned notes: handwritten face, revealed right to left, leader and an un-closed ring
      for (const n of story.notes || []) {
        if (st < n.t) continue; const u = ease((st - n.t) / 0.9), col = P[n.color] || n.color || P.ink;
        const [mx, my] = S(wx(n.year), wy(val[n.year])), nx = mx + n.dx * K.z, ny = my + n.dy * K.z, sy = Math.sign(n.dy) || -1;
        g.strokeStyle = col; g.lineWidth = 2.2 * K.z; g.beginPath(); g.arc(mx, my, 20 * K.z, 0.6, 0.6 + 5.6 * Math.min(1, u * 2)); g.stroke();
        T.region("ring:" + n.year, "shape", mx - 23 * K.z, my - 23 * K.z, mx + 23 * K.z, my + 23 * K.z);
        if (u > 0.3) { const lu = ease((u - 0.3) / 0.4); g.beginPath(); g.moveTo(mx, my + sy * 22 * K.z);
          g.quadraticCurveTo(mx + n.dx * 0.15 * K.z, ny - n.dy * 0.1 * K.z, lerp(mx, nx, lu), lerp(my + sy * 22 * K.z, ny + (n.dy < 0 ? 26 : -40) * K.z, lu)); g.stroke();
          const ex = lerp(mx, nx, lu), ey = lerp(my + sy * 22 * K.z, ny + (n.dy < 0 ? 26 : -40) * K.z, lu), cx = mx + n.dx * 0.15 * K.z, cy = ny - n.dy * 0.1 * K.z;
          T.region("leader:" + n.year, "shape", Math.min(mx, ex, cx) - 3, Math.min(my, ey, cy) - 3, Math.max(mx, ex, cx) + 3, Math.max(my, ey, cy) + 3); }
        const txt = fill(n.text, val); font(notePx * K.z, 700, NF); g.textAlign = "center"; const tw = g.measureText(txt).width, rv = ease((u - 0.25) / 0.75);
        const cx0 = nx + tw / 2 - tw * rv - 6, cy0 = ny - 60 * K.z, cx1 = cx0 + tw * rv + 12, cy1 = cy0 + 110 * K.z;
        g.save(); g.beginPath(); g.rect(cx0, cy0, cx1 - cx0, cy1 - cy0); g.clip(); g.fillStyle = col;
        T.text(g, "note:" + n.year, txt, nx, ny, { clip: [cx0, cy0, cx1, cy1] }); g.restore();
      }

      // caption band (screen space)
      const capY = H - 330;
      g.fillStyle = P.paper; g.fillRect(0, capY, W, 330);
      g.strokeStyle = P.ink; g.lineWidth = 1.5; g.beginPath(); g.moveTo(L, capY + 30); g.lineTo(R, capY + 30); g.stroke();
      if (last) { g.fillStyle = P.soft; font(26, 500); g.textAlign = "right"; g.direction = "ltr"; T.text(g, "range", D[0][0] + " – " + last[0], R, capY + 68, ST); g.direction = "rtl"; }
      const caps = cold && t < cold.until ? [[0, cold.until, cold.caption]] : story.captions || [];
      const cp = caps.find((c) => t >= c[0] && t < c[1]);
      if (cp && cp[2]) { g.globalAlpha = Math.max(0, Math.min(1, cp[0] === 0 ? 1 : (t - cp[0]) / 0.2, (cp[1] - t) / 0.2)); g.fillStyle = P.ink;
        g.textAlign = "right"; const ls = fill(cp[2], val).split("\n");
        // one size for every line of the caption: the widest line sets it
        const px = Math.min(...ls.map((l) => T.fitPx(g, l, capPx, T.safe.width - 4, (p) => font(p, 700)))); font(px, 700);
        ls.forEach((l, i) => T.text(g, "caption:" + i, l, R, capY + 140 + (i - (ls.length - 1) / 2) * 58 + (ls.length - 1) * 12, ST)); g.globalAlpha = 1; }
      g.fillStyle = P.soft; g.textAlign = "right"; T.fitPx(g, story.source_line || "", 26, T.safe.width - 4, (p) => font(p, 400));
      T.text(g, "source", story.source_line || "", R, H - 108, ST);
      if (story.handle && t > (story.handle_at || 0)) { g.globalAlpha = ease((t - (story.handle_at || 0)) / 0.4); g.fillStyle = P.hero; font(32, 700);
        g.direction = "ltr"; g.textAlign = "left"; T.text(g, "handle", story.handle, L, H - 56, ST); g.direction = "rtl"; g.globalAlpha = 1; }
      T.publish();
    }
    return { render, fill: (s) => fill(s, val) };
  }

  function bind(tl, engine, duration) {
    const clock = { t: 0 };
    tl.to(clock, { t: duration, duration: duration, ease: "none", onUpdate: () => engine.render(tl.time()) }, 0);
    const base = tl.render.bind(tl);
    tl.render = function () { const r = base.apply(null, arguments); engine.render(tl.time()); return r; };
    window.addEventListener("hf-seek", (ev) => { const s = ev && ev.detail ? Number(ev.detail.time) : NaN; if (isFinite(s)) engine.render(s); });
    engine.render(0);
    return tl;
  }
  window.MSDataStory = { create, bind, fill, DEFAULTS: DEF };
})();
