/*
  lib/world.js — Motion Studio world camera (MS.world).

  One large "world" layer that a camera travels across, so a video reads as one
  continuous shot instead of separate cards. Every scene is a place in the
  world; the camera moves, whips, dives and shakes between them.

  Adds tweens to the composition's ONE paused GSAP timeline at absolute
  positions (seconds). Deterministic and seek-safe: no randomness, no clocks,
  no async, finite tweens only. Animates transform on three DOM wrappers; it
  never reads, draws or modifies media pixels.

  Load after GSAP and lib/motion.js with a script tag whose src is lib/world.js.
  (Never write a closing script tag in this file: HyperFrames inlines it.)
  Reference: WORLD_CAMERA.md. Design credit: NOTICE (video-explainer, MIT).

  Markup (world coordinates: 0,0 is the pivot point; place children with
  position:absolute and left/top around it):

    <div id="world-view">
      <div class="ms-world-pivot"><div class="ms-world"> ...places... </div></div>
    </div>

  API (view = the #world-view selector; at = seconds):
    MS.world.mount(tl, view, { x, y, scale, rot, origin: [0.5, 0.5] })
    MS.world.moveTo(tl, view, at, { x, y, scale, rot, duration: 1.1, ease })
    MS.world.whipTo(tl, view, at, { x, y, scale, rot, duration: 0.55 })
    MS.world.focus(tl, view, at, { target: "#place", fill: 0.8, duration: 1.1 })
    MS.world.dive(tl, view, at, { peak: 4, duration: 0.85, toX, toY, toScale })
    MS.world.shake(tl, view, at, { duration: 0.32, amp: 12 })

  Text safety: text inside the world fades as the camera carries it toward the
  safe margin and is not drawn once any of it would cross the margin or the
  frame edge, so a camera move never leaves a cut word on screen. Shapes and
  pictures are not affected. mount options: textMargin (px, default the
  template margin 100/1920 of the view width, plus 8), textFade (px, 24),
  fadeText: false to turn it off. The fade is a CSS filter on each text leaf,
  so it never fights an opacity tween (withheld text is also visibility: hidden);
  it is recomputed on every timeline render.
*/
(function (root) {
  "use strict";

  function opt(o, key, fallback) {
    return o && o[key] !== undefined ? o[key] : fallback;
  }
  function one(target) {
    return typeof target === "string" ? document.querySelector(target) : target;
  }

  // camera state per view selector; the pose is the one in force at build
  // time (mount), used to measure focus targets.
  var views = {};

  // ---- text edge fade -------------------------------------------------------
  // Elements in the world that hold their own visible text (outermost only, so
  // a fade is never applied twice), outside SVG.
  function textLeaves(world) {
    if (typeof world.querySelectorAll !== "function") return [];
    var out = [], all = world.querySelectorAll("*");
    for (var i = 0; i < all.length; i++) {
      var n = all[i], own = false;
      if (n.closest && n.closest("svg")) continue;
      for (var c = n.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3 && /\S/.test(c.nodeValue)) { own = true; break; }
      }
      if (!own) continue;
      var nested = false;
      for (var j = 0; j < out.length; j++) if (out[j].contains(n)) { nested = true; break; }
      if (!nested) out.push(n);
    }
    return out;
  }
  // Extent of the glyphs themselves, not of the element's box.
  function textRect(n) {
    if (root.document && root.document.createRange) {
      var rg = root.document.createRange();
      rg.selectNodeContents(n);
      var b = rg.getBoundingClientRect();
      if (b && b.width > 0) return b;
    }
    return n.getBoundingClientRect();
  }
  function fadeText(r) {
    if (!r.texts.length) return;
    var v = r.el.getBoundingClientRect(), m = r.textMargin, band = r.textFade;
    for (var i = 0; i < r.texts.length; i++) {
      var n = r.texts[i], b = textRect(n), k = 1;
      if (b.width > 0 && b.height > 0) {
        var d = Math.min(b.left - v.left - m, v.right - m - b.right, b.top - v.top, v.bottom - b.bottom);
        k = d <= 0 ? 0 : Math.min(1, d / band);
      }
      var f = k >= 1 ? "" : "opacity(" + k.toFixed(3) + ")";
      if (n.style.filter !== f) n.style.filter = f;
      // withheld text is also hidden, so layout checks do not count it as text
      if (k <= 0) { if (!n.__msHidden) { n.style.visibility = "hidden"; n.__msHidden = true; } }
      else if (n.__msHidden) { n.style.visibility = ""; n.__msHidden = false; }
    }
  }
  function fadeAll() {
    for (var key in views) if (Object.prototype.hasOwnProperty.call(views, key)) fadeText(views[key]);
  }
  // Recompute after every render of the timeline (seek, scrub, play), and on
  // HyperFrames' own seek event (the render path).
  function hook(tl) {
    if (tl.__msWorldHooked || typeof tl.render !== "function") return;
    var render = tl.render;
    tl.render = function () { var out = render.apply(this, arguments); fadeAll(); return out; };
    tl.__msWorldHooked = true;
    if (root.addEventListener) root.addEventListener("hf-seek", fadeAll);
  }

  function rig(view) {
    var r = views[view];
    if (!r) throw new Error("MS.world: mount(tl, \"" + view + "\") must run first");
    return r;
  }

  function mount(tl, view, o) {
    var el = one(view);
    if (!el) throw new Error("MS.world: no element for " + view);
    var pivot = el.querySelector(".ms-world-pivot");
    var world = el.querySelector(".ms-world");
    if (!pivot || !world) throw new Error("MS.world: " + view + " needs .ms-world-pivot > .ms-world");
    var origin = opt(o, "origin", [0.5, 0.5]);
    el.style.position = el.style.position || "absolute";
    if (!el.style.inset && !el.style.width) el.style.inset = "0";
    el.style.overflow = "hidden";
    pivot.style.position = "absolute";
    pivot.style.left = origin[0] * 100 + "%";
    pivot.style.top = origin[1] * 100 + "%";
    pivot.style.width = "0";
    pivot.style.height = "0";
    world.style.position = "absolute";
    world.style.left = "0";
    world.style.top = "0";
    world.style.width = "0";
    world.style.height = "0";
    world.style.overflow = "visible";
    var pose = { x: opt(o, "x", 0), y: opt(o, "y", 0), scale: opt(o, "scale", 1), rot: opt(o, "rot", 0) };
    // Applied immediately and again at 0 so seeking back to the start restores it.
    root.gsap.set(world, { x: -pose.x, y: -pose.y });
    root.gsap.set(pivot, { scale: pose.scale, rotation: pose.rot, x: 0, y: 0 });
    tl.set(world, { x: -pose.x, y: -pose.y }, 0);
    tl.set(pivot, { scale: pose.scale, rotation: pose.rot }, 0);
    var vw = el.clientWidth || 1080;
    views[view] = { el: el, pivot: pivot, world: world, mountPose: pose,
      texts: opt(o, "fadeText", true) ? textLeaves(world) : [],
      textMargin: opt(o, "textMargin", Math.round(vw * 100 / 1920) + 8),
      textFade: opt(o, "textFade", 24) };
    hook(tl);
    fadeText(views[view]);
  }

  function moveTo(tl, view, at, o) {
    var r = rig(view);
    var dur = opt(o, "duration", 1.1);
    var ease = opt(o, "ease", "power3.inOut");
    var w = { duration: dur, ease: ease }, p = { duration: dur, ease: ease };
    var moveW = false, moveP = false;
    if (o && o.x !== undefined) { w.x = -o.x; moveW = true; }
    if (o && o.y !== undefined) { w.y = -o.y; moveW = true; }
    if (o && o.scale !== undefined) { p.scale = o.scale; moveP = true; }
    if (o && o.rot !== undefined) { p.rotation = o.rot; moveP = true; }
    if (moveW) tl.to(r.world, w, at);
    if (moveP) tl.to(r.pivot, p, at);
  }

  function whipTo(tl, view, at, o) {
    var cfg = {};
    for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) cfg[k] = o[k];
    if (cfg.duration === undefined) cfg.duration = 0.55;
    if (cfg.ease === undefined) cfg.ease = "expo.inOut";
    moveTo(tl, view, at, cfg);
  }

  // World-space box of a place, measured against the mount pose (rotation 0).
  function placeBox(view, target) {
    var r = rig(view);
    var node = one(target);
    if (!node) throw new Error("MS.world.focus: no element for " + target);
    var s = r.mountPose.scale || 1;
    var wr = r.world.getBoundingClientRect();
    var nr = node.getBoundingClientRect();
    return {
      cx: (nr.left + nr.width / 2 - wr.left) / s,
      cy: (nr.top + nr.height / 2 - wr.top) / s,
      w: nr.width / s,
      h: nr.height / s
    };
  }

  // Frame one place: center it and scale it to `fill` of the view.
  function focus(tl, view, at, o) {
    var r = rig(view);
    var box = placeBox(view, opt(o, "target", null));
    var fill = opt(o, "fill", 0.8);
    var vw = r.el.clientWidth, vh = r.el.clientHeight;
    var scale = opt(o, "scale", Math.min(vw * fill / Math.max(box.w, 1), vh * fill / Math.max(box.h, 1)));
    moveTo(tl, view, at, { x: box.cx, y: box.cy, scale: scale, rot: opt(o, "rot", undefined),
      duration: opt(o, "duration", 1.1), ease: opt(o, "ease", "power3.inOut") });
  }

  // Zoom hard into the current point (or x,y); optionally cut through to a new
  // place (toX/toY/toScale) at the peak, like flying through a portal.
  function dive(tl, view, at, o) {
    var r = rig(view);
    var dur = opt(o, "duration", 0.85), half = dur / 2;
    var inW = { duration: half, ease: "power3.in" }, hasW = false;
    if (o && o.x !== undefined) { inW.x = -o.x; hasW = true; }
    if (o && o.y !== undefined) { inW.y = -o.y; hasW = true; }
    if (hasW) tl.to(r.world, inW, at);
    tl.to(r.pivot, { scale: opt(o, "peak", 4), duration: half, ease: "power3.in" }, at);
    var portal = o && (o.toX !== undefined || o.toY !== undefined || o.toScale !== undefined);
    if (portal) {
      var jump = {};
      if (o.toX !== undefined) jump.x = -o.toX;
      if (o.toY !== undefined) jump.y = -o.toY;
      tl.set(r.world, jump, at + half);
      tl.to(r.pivot, { scale: opt(o, "toScale", 1), duration: half, ease: "power3.out" }, at + half);
    }
  }

  // Deterministic decaying shake on the pivot's x/y; ends exactly at rest.
  function shake(tl, view, at, o) {
    var r = rig(view);
    var dur = opt(o, "duration", 0.32), amp = opt(o, "amp", 12);
    var steps = Math.max(4, Math.round(dur * 30));
    var frames = [];
    for (var i = 1; i < steps; i++) {
      var k = 1 - i / steps;
      frames.push({ x: Math.sin(i * 2.399) * amp * k, y: Math.cos(i * 1.711) * amp * k * 0.7 });
    }
    frames.push({ x: 0, y: 0 });
    tl.to(r.pivot, { keyframes: frames, duration: dur, ease: "none" }, at);
  }

  root.MS = root.MS || {};
  root.MS.world = {
    mount: mount,
    moveTo: moveTo,
    whipTo: whipTo,
    focus: focus,
    dive: dive,
    shake: shake,
    placeBox: placeBox,
    fadeText: fadeAll
  };
})(window);
