/* Motion Studio style: spreadsheet-ar (Spreadsheet Film, Arabic RTL).
 *
 * A whole film inside one drawn spreadsheet window. Deterministic: MSSheet.render(t)
 * draws the frame at t seconds from the story JSON alone. HyperFrames drives it through
 * MSSheet.bind(tl), which redraws whenever the paused GSAP timeline renders (seek or play).
 *
 * Story (JSON, <script type="application/json" id="ms-style-story">): see STYLE.md §Story.
 * Text goes through MSCanvasText (lib/canvas-text.js, loaded first): story text stays
 * out of the safe margin, the window's own interface is declared "chrome", and every
 * item is published to the production trace for text-safety QA.
 */
(function () {
  "use strict";
  const DEF = {
    font: "Alexandria",
    palette: { shell: "#e9e7e1", shell2: "#f4f3ef", title: "#d9d6cf", line: "#dcdad3", ink: "#1d1b19",
      grey: "#7a766f", sel: "#1f6b45", selSoft: "#d3e6da", good: "#bfe8c9", goodInk: "#17623a",
      cost: "#f6d4cf", costInk: "#8c2a1e", sum: "#e5e9f7", hero: "#e8743b", heroSoft: "#fbe1d2",
      heroInk: "#9a3d12", blue: "#2f5fd0", red: "#d8392b", note: "#fff6bf",
      scale: ["#e8743b", "#f39a66", "#f8bf98", "#fbd9c2", "#fdebdf", "#fff4ec"] },
    cell_px: 30, row_height: 70, rows: 60,
    columns: [330, 230, 150, 150, 150, 150, 150, 150, 150, 150, 150, 150],
  };
  const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  const ease = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
  const lerp = (a, b, u) => a + (b - a) * u;
  const clamp01 = (u) => Math.max(0, Math.min(1, u));
  function hex(c) { return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)); }
  function mix(a, b, u) { const A = hex(a), B = hex(b); return "rgb(" + A.map((v, i) => Math.round(v + (B[i] - v) * u)).join(",") + ")"; }
  function parse(ref) { const m = /^([A-Z])(\d+)$/.exec(ref); return [LETTERS.indexOf(m[1]), +m[2] - 1]; }
  function range(r) { const [a, b] = r.split(":"); const [c0, r0] = parse(a), [c1, r1] = parse(b || a);
    return [Math.min(c0, c1), Math.min(r0, r1), Math.max(c0, c1), Math.max(r0, r1)]; }

  function create(canvas, story) {
    const W = canvas.width, H = canvas.height, g = canvas.getContext("2d");
    const T = window.MSCanvasText.create(canvas, { margin: story.safe_margin || 64 });
    const UI = { kind: "chrome" };
    const P = Object.assign({}, DEF.palette, story.palette || {});
    const F = story.font || DEF.font, CPX = story.cell_px || DEF.cell_px, ROWH = story.row_height || DEF.row_height;
    const colW = story.columns || DEF.columns, NROWS = story.rows || DEF.rows;
    const colX = [0]; for (const w of colW) colX.push(colX[colX.length - 1] + w);
    const edits = (story.edits || []).slice().sort((a, b) => a.t - b.t);
    const cold = story.cold_open || null;

    // shell geometry (screen space, never zooms)
    const TITLE = 84, TOOL = 64, FBAR = 96, CHEAD = 50, TABS = 60, STATUS = 52, RH_W = 78;
    const TOP = TITLE + TOOL + FBAR + CHEAD, BOT = H - TABS - STATUS;
    const VX0 = 0, VX1 = W - RH_W, VY0 = TOP, VY1 = BOT;

    function camAt(keys, t) {
      let i = 0; while (i < keys.length - 2 && t > keys[i + 1][0]) i++;
      const [t0, x0, y0, z0] = keys[i], [t1, x1, y1, z1] = keys[Math.min(i + 1, keys.length - 1)];
      const u = t1 > t0 ? ease((t - t0) / (t1 - t0)) : 1;
      const z = 1 / lerp(1 / z0, 1 / z1, u);
      return clampCam(lerp(x0, x1, u), lerp(y0, y1, u), z);
    }
    // the sheet cannot scroll right of column A (RTL) or above row 1
    function clampCam(x, y, z) {
      const halfW = (VX1 - VX0) / 2 / z, halfH = (VY1 - VY0) / 2 / z;
      return { x: Math.max(x, halfW), y: Math.max(y, halfH - 30 / z), z };
    }
    function toScreen(wx, wy, k) { return [(VX0 + VX1) / 2 - (wx - k.x) * k.z, (VY0 + VY1) / 2 + (wy - k.y) * k.z - 30]; }
    function cellRect(c0, r0, c1, r1, k) {
      const [xr, yt] = toScreen(colX[c0], r0 * ROWH, k), [xl, yb] = toScreen(colX[c1 + 1], (r1 + 1) * ROWH, k);
      return [xl, yt, xr - xl, yb - yt];
    }
    function sheetState(t) {
      const cells = {}; let editing = null, active = "A1";
      for (const e of edits) {
        if (t < e.t) break;
        active = e.ref;
        const chars = [...e.input], u = (t - e.t) / e.dur;
        if (u < 1) { const txt = chars.slice(0, Math.max(1, Math.ceil(u * chars.length))).join("");
          editing = e; cells[e.ref] = { e, text: txt, editing: true }; }
        else cells[e.ref] = { e, text: e.shown != null ? e.shown : e.input, done: t - (e.t + e.dur) };
      }
      return { cells, editing, active };
    }
    function font(px, w) { g.font = (w || 400) + " " + px + "px " + F; }
    function ruleFor(key, t) {
      for (const r of story.rules || []) if (t >= r.t && r.cells.indexOf(key) >= 0) return { r, p: ease((t - r.t) / 0.25) };
      return null;
    }

    function render(t) {
      // cold open: the answer first, then a fast rewind into the build
      let st = t, k;
      if (cold && t < cold.until) {
        const rw = cold.rewind || 0.4, r0 = cold.until - rw;
        if (t < r0) { st = cold.state_at; k = clampCam(cold.camera[0], cold.camera[1], cold.camera[2]); }
        else { const u = ease((t - r0) / rw); st = lerp(cold.state_at, cold.until, u);
          const a = clampCam(cold.camera[0], cold.camera[1], cold.camera[2]), b = camAt(story.camera, cold.until);
          k = { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), z: 1 / lerp(1 / a.z, 1 / b.z, u) }; }
      } else k = camAt(story.camera, t);
      const S = sheetState(st);

      T.begin(); g.setTransform(1, 0, 0, 1, 0, 0); g.direction = "rtl"; g.textBaseline = "middle";
      g.fillStyle = "#ffffff"; g.fillRect(0, 0, W, H);
      g.save(); g.beginPath(); g.rect(VX0, VY0, VX1 - VX0, VY1 - VY0); g.clip();

      // payoff: banded colour scale radiating from one cell over the empty sheet
      const pay = story.payoff;
      if (pay && st > pay.t) {
        const [hc, hr] = parse(pay.from), sc = pay.scale || P.scale;
        for (let r = 0; r < NROWS; r++) for (let c = 0; c < colW.length; c++) {
          const d = Math.max(Math.abs(c - hc), Math.abs(r - hr)), tt = pay.t + d * (pay.step || 0.11);
          if (st < tt || S.cells[LETTERS[c] + (r + 1)]) continue;
          const [x, y, w, h] = cellRect(c, r, c, r, k);
          const band = sc[Math.min(sc.length - 1, Math.floor(d / 1.5))];
          g.fillStyle = d % 2 ? band : mix(band, "#000000", 0.06); g.fillRect(x, y, w, h); T.region("pay:" + c + ":" + r, "shape", x, y, x + w, y + h);
          if (st - tt < 0.12) { g.fillStyle = "rgba(255,255,255,.85)"; g.fillRect(x, y, w, h); }
        }
      }

      // cells
      for (const key in S.cells) {
        const cell = S.cells[key], e = cell.e, [c, r] = parse(key);
        const c1 = e.merge ? c + e.merge - 1 : c, [x, y, w, h] = cellRect(c, r, c1, r, k);
        let fill = null, ink = P.ink, weight = 400, size = CPX;
        if (e.kind === "title") { weight = 700; ink = P.grey; size = CPX * 0.9; }
        if (e.kind === "head") weight = 700;
        if (!cell.editing) {
          if (e.kind === "good") { fill = P.good; ink = P.goodInk; weight = 700; }
          if (e.kind === "cost") { fill = P.cost; ink = P.costInk; }
          if (e.kind === "sum") { fill = P.sum; weight = 700; }
          if (e.kind === "hero") { fill = P.heroSoft; ink = P.heroInk; weight = 800; size = CPX * 1.15; }
        }
        const rule = ruleFor(key, st);
        if (rule && rule.r.style === "alert") {
          if (fill) { fill = mix(fill.startsWith("#") ? fill : "#ffffff", P.red, rule.p); ink = mix(ink, "#ffffff", rule.p); }
          else ink = P.red;
          weight = 800;
        }
        if (fill) { g.fillStyle = fill; g.fillRect(x, y, w, h); T.region("fill:" + key, "shape", x, y, x + w, y + h); }
        if (!cell.editing && cell.done < 0.12 && fill) { g.fillStyle = "rgba(255,255,255,.8)"; g.fillRect(x, y, w, h); }
        const pop = !cell.editing && cell.done < 0.25 && e.shown != null ? 1 + 0.3 * (1 - cell.done / 0.25) : 1;
        font(size * k.z * pop, weight); g.fillStyle = ink;
        const numeric = /^[=0-9\-]/.test(cell.text) || /%$/.test(cell.text);
        g.save(); g.beginPath(); g.rect(x, y, w, h); if (!e.merge) g.clip();
        // visible part: the viewport, and the cell itself unless it is merged
        const vis = [Math.max(VX0, e.merge ? VX0 : x), Math.max(VY0, y), Math.min(VX1, e.merge ? VX1 : x + w), Math.min(VY1, y + h)];
        const co = { paint: !!fill, clip: vis };
        if (numeric) { g.direction = "ltr"; g.textAlign = "left"; T.text(g, "cell:" + key, cell.text, x + 14 * k.z, y + h / 2 + 1, co); }
        else { g.direction = "rtl"; g.textAlign = "right"; T.text(g, "cell:" + key, cell.text, x + w - 14 * k.z, y + h / 2 + 1, co); }
        g.restore(); g.direction = "rtl";
      }

      // grid
      g.strokeStyle = P.line; g.lineWidth = 1;
      for (let c = 0; c <= colW.length; c++) { const [x] = toScreen(colX[c], 0, k); g.beginPath(); g.moveTo(x, VY0); g.lineTo(x, VY1); g.stroke(); }
      for (let r = 0; r <= NROWS; r++) { const [, y] = toScreen(0, r * ROWH, k); g.beginPath(); g.moveTo(VX0, y); g.lineTo(VX1, y); g.stroke(); }

      // reference boxes while a formula is typed and just after
      let lastRef = null; for (const e of edits) if (st >= e.t && e.refs && st < e.t + e.dur + 0.9) lastRef = e;
      if (lastRef) for (const [rr, colName] of lastRef.refs) {
        const col = P[colName] || colName, [c0, r0, c1, r1] = range(rr), [x, y, w, h] = cellRect(c0, r0, c1, r1, k);
        g.fillStyle = col + "18"; g.fillRect(x, y, w, h); g.strokeStyle = col; g.lineWidth = 3; g.setLineDash([10, 6]);
        g.lineDashOffset = -st * 40; g.strokeRect(x + 1.5, y + 1.5, w - 3, h - 3); g.setLineDash([]); T.region("ref:" + rr, "shape", x, y, x + w, y + h);
      }

      // the hero: the selected cell, with its fill handle (RTL: bottom-left)
      { const [c, r] = parse(S.active), e = S.cells[S.active] && S.cells[S.active].e, c1 = e && e.merge ? c + e.merge - 1 : c;
        const [x, y, w, h] = cellRect(c, r, c1, r, k);
        g.strokeStyle = P.sel; g.lineWidth = 4; g.strokeRect(x, y, w, h); g.fillStyle = P.sel; g.fillRect(x - 6, y + h - 6, 12, 12);
        T.region("selection", "chrome", x - 6, y - 2, x + w + 2, y + h + 6); }

      // end card: a merged range with a border
      const ec = story.end_card;
      if (ec && t > ec.t) {
        const u = ease((t - ec.t) / 0.35), [c0, r0, c1, r1] = range(ec.range), [x, y, w, h] = cellRect(c0, r0, c1, r1, k);
        g.globalAlpha = u; g.fillStyle = "#ffffff"; g.fillRect(x, y, w, h); T.region("endcard", "shape", x, y, x + w, y + h, u);
        g.strokeStyle = P.ink; g.lineWidth = 3; g.strokeRect(x, y, w, h); g.textAlign = "center";
        const n = ec.lines.length + (ec.handle ? 1 : 0);
        ec.lines.forEach(([txt, col], i) => { g.fillStyle = P[col] || col; font(ec.px || 48, 800); T.text(g, "endcard:" + i, txt, x + w / 2, y + h * (i + 0.75) / (n + 0.5)); });
        if (ec.handle && t > ec.t + 0.9) { g.globalAlpha = ease((t - ec.t - 0.9) / 0.3); g.fillStyle = P.grey; font(32, 500);
          g.direction = "ltr"; T.text(g, "handle", ec.handle, x + w / 2, y + h * (n - 0.25) / (n + 0.5)); g.direction = "rtl"; }
        g.globalAlpha = 1;
      }
      g.restore();

      // ---------- shell ----------
      g.fillStyle = P.shell2; g.fillRect(0, TOP - CHEAD, W, CHEAD); font(20, 500); g.textAlign = "center";
      for (let c = 0; c < colW.length; c++) {
        const [xr] = toScreen(colX[c], 0, k), [xl] = toScreen(colX[c + 1], 0, k); if (xr < 0) continue;
        const act = LETTERS[c] === S.active[0];
        if (act) { g.fillStyle = P.selSoft; g.fillRect(xl, TOP - CHEAD, xr - xl, CHEAD); }
        g.fillStyle = act ? P.sel : P.grey; T.text(g, "col:" + LETTERS[c], LETTERS[c], (xl + xr) / 2, TOP - CHEAD / 2, UI);
        g.strokeStyle = P.line; g.beginPath(); g.moveTo(xl, TOP - CHEAD); g.lineTo(xl, TOP); g.stroke();
      }
      g.fillStyle = P.shell2; g.fillRect(VX1, VY0, RH_W, VY1 - VY0);
      g.save(); g.beginPath(); g.rect(VX1, VY0, RH_W, VY1 - VY0); g.clip();
      for (let r = 0; r < NROWS; r++) {
        const [, yt] = toScreen(0, r * ROWH, k), [, yb] = toScreen(0, (r + 1) * ROWH, k); if (yb < VY0 || yt > VY1) continue;
        const act = +S.active.slice(1) === r + 1;
        if (act) { g.fillStyle = P.selSoft; g.fillRect(VX1, yt, RH_W, yb - yt); }
        g.fillStyle = act ? P.sel : P.grey; font(19, 500); T.text(g, "row:" + (r + 1), String(r + 1), VX1 + RH_W / 2, (yt + yb) / 2, Object.assign({ clip: [VX1, VY0, W, VY1] }, UI));
        g.strokeStyle = P.line; g.beginPath(); g.moveTo(VX1, yb); g.lineTo(W, yb); g.stroke();
      }
      g.restore();
      g.fillStyle = P.shell; g.fillRect(VX1, TOP - CHEAD, RH_W, CHEAD);
      // title bar, toolbar
      g.fillStyle = P.title; g.fillRect(0, 0, W, TITLE); g.fillStyle = P.ink; font(26, 600); g.direction = "ltr";
      T.text(g, "file_name", story.file_name || "ملف.xlsx", W / 2, TITLE / 2, UI); g.direction = "rtl";
      ["#e0695c", "#e6b84c", "#6dbb6a"].forEach((c, i) => { g.fillStyle = c; g.beginPath(); g.arc(W - 40 - i * 32, TITLE / 2, 10, 0, 7); g.fill(); });
      g.fillStyle = P.shell; g.fillRect(0, TITLE, W, TOOL);
      for (let i = 0; i < 9; i++) { g.fillStyle = "#cfccc4"; g.fillRect(W - 64 - i * 66, TITLE + 14, 46, 36); }
      // formula bar: name box (right), fx, formula (formulas read left to right, as in real spreadsheets)
      const FY = TITLE + TOOL; g.fillStyle = P.shell2; g.fillRect(0, FY, W, FBAR);
      g.fillStyle = "#ffffff"; g.strokeStyle = "#bdb9b0"; g.lineWidth = 1;
      g.fillRect(W - 160, FY + 18, 140, 60); g.strokeRect(W - 160, FY + 18, 140, 60);
      g.fillStyle = P.ink; font(26, 600); g.textAlign = "center"; g.direction = "ltr"; T.text(g, "name_box", S.active, W - 90, FY + 48, UI);
      g.fillStyle = P.grey; font(26, 400); T.text(g, "fx", "fx", W - 200, FY + 48, UI);
      g.fillStyle = "#ffffff"; g.fillRect(20, FY + 18, W - 250, 60); g.strokeRect(20, FY + 18, W - 250, 60);
      const fb = S.cells[S.active]; const ftxt = fb ? (fb.editing ? fb.text : fb.e.input) : "";
      const isF = /^[=0-9\-]/.test(ftxt); font(30, 500); g.textAlign = isF ? "left" : "right"; g.direction = isF ? "ltr" : "rtl";
      const fx = isF ? 40 : W - 250; let caretX;
      if (isF && fb && fb.e.refs) {   // colour the referenced ranges, as real formula bars do
        let x = fx, seg = 0;
        for (const p of ftxt.split(/([A-Z]\d+(?::[A-Z]\d*)?)/)) {
          const ref = fb.e.refs.find((r) => r[0] === p || (p.length > 1 && r[0].startsWith(p)));
          g.fillStyle = ref ? (P[ref[1]] || ref[1]) : P.ink; T.text(g, "formula:" + seg++, p, x, FY + 48, UI); x += g.measureText(p).width;
        }
        caretX = x + 2;
      } else { g.fillStyle = P.ink; T.text(g, "formula", ftxt, fx, FY + 48, UI); const wv = g.measureText(ftxt).width; caretX = isF ? fx + wv + 2 : fx - wv - 4; }
      if (fb && fb.editing && Math.floor(t * 4) % 2 === 0) { g.fillStyle = P.ink; g.fillRect(caretX, FY + 28, 2, 40); }
      g.direction = "rtl";
      // tabs and status bar
      g.fillStyle = P.shell; g.fillRect(0, BOT, W, TABS); g.textAlign = "center";
      (story.tabs || ["ورقة1"]).forEach((name, i) => {
        if (i === 0) { g.fillStyle = "#ffffff"; g.fillRect(W - 250, BOT, 210, TABS - 10); }
        g.fillStyle = i === 0 ? P.sel : P.grey; font(22, i === 0 ? 700 : 500); T.text(g, "tab:" + i, name, W - 145 - i * 210, BOT + 26, UI);
      });
      g.fillStyle = P.title; g.fillRect(0, H - STATUS, W, STATUS); g.fillStyle = P.ink; font(20, 500);
      g.textAlign = "right"; T.text(g, "status", S.editing ? "إدخال" : "جاهز", W - 24, H - STATUS / 2, UI);
      g.textAlign = "left"; g.direction = "ltr"; T.text(g, "zoom", "Zoom " + Math.round(k.z * 100) + "%", 24, H - STATUS / 2, UI); g.direction = "rtl";

      // caption as a cell comment: pale yellow note, ink border, red corner triangle
      const caps = (cold && t < cold.until) ? [[0, cold.until, cold.caption]] : (story.captions || []);
      const cp = caps.find((s) => t >= s[0] && t < s[1]);
      if (cp && cp[2]) {
        // the comment's text keeps 42 px inside its right edge (W - 82) and must end inside the safe margin
        T.fitPx(g, cp[2], story.caption_px || 42, W - 86 - T.safe.left, (p) => font(p, 700));
        const tw = g.measureText(cp[2]).width, bw = Math.min(W - 80, tw + 84), bh = 104;
        const bx = W - 40 - bw, by = BOT - 170, a = Math.min(1, (t - cp[0]) / 0.15 || 1, (cp[1] - t) / 0.15);
        g.globalAlpha = clamp01(a); g.fillStyle = P.note; g.fillRect(bx, by, bw, bh);
        g.strokeStyle = P.ink; g.lineWidth = 2; g.strokeRect(bx, by, bw, bh);
        g.fillStyle = P.red; g.beginPath(); g.moveTo(bx + bw, by); g.lineTo(bx + bw - 24, by); g.lineTo(bx + bw, by + 24); g.fill();
        T.region("caption_box", "shape", bx, by, bx + bw, by + bh, g.globalAlpha);
        g.fillStyle = P.ink; g.textAlign = "right"; T.text(g, "caption", cp[2], bx + bw - 42, by + bh / 2 + 2, { still: true }); g.globalAlpha = 1;
      }
      T.publish();
    }
    return { render };
  }

  // HyperFrames: the render seeks through its deterministic-adapter event "hf-seek"
  // (detail.time, seconds). Preview and plain GSAP playback go through the timeline.
  // Every path draws the same frame for the same time.
  function bind(tl, engine, duration) {
    const clock = { t: 0 };
    tl.to(clock, { t: duration, duration: duration, ease: "none", onUpdate: () => engine.render(tl.time()) }, 0);
    const base = tl.render.bind(tl);
    tl.render = function () { const r = base.apply(null, arguments); engine.render(tl.time()); return r; };
    window.addEventListener("hf-seek", (ev) => { const s = ev && ev.detail ? Number(ev.detail.time) : NaN; if (isFinite(s)) engine.render(s); });
    engine.render(0);
    return tl;
  }
  window.MSSheet = { create, bind, DEFAULTS: DEF };
})();
