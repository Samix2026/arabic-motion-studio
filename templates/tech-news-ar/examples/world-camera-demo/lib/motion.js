/*
  lib/motion.js — Motion Studio motion grammar + screenshot choreography.

  Adds tweens to ONE paused GSAP timeline at absolute positions (seconds).
  Deterministic and seek-safe: no randomness, no clocks, no async, finite
  tweens only. Animates transform, opacity and clip-path on DOM elements;
  it never reads, draws or modifies media pixels or source files.

  Load after GSAP with a script tag whose src is lib/motion.js.
  (Never write a closing script tag in this file: HyperFrames inlines it.)
  Registry of ids:  lib/grammars.json
*/
(function (root) {
  "use strict";

  function opt(o, key, fallback) {
    return o && o[key] !== undefined ? o[key] : fallback;
  }
  function one(target) {
    return typeof target === "string" ? document.querySelector(target) : target;
  }
  function list(target) {
    if (typeof target === "string") return Array.prototype.slice.call(document.querySelectorAll(target));
    return Array.prototype.concat(target);
  }

  // ------------------------------------------------------------ entries
  var enter = {
    // opacity 0 -> 1, scale 0.96 -> 1
    fadeScale: function (tl, target, at, o) {
      tl.fromTo(target, { opacity: 0, scale: opt(o, "scale", 0.96) },
        { opacity: 1, scale: 1, duration: opt(o, "duration", 0.6), ease: opt(o, "ease", "expo.out") }, at);
    },
    // RTL: content enters from the right (+x) toward its resting place
    rtlSlide: function (tl, target, at, o) {
      tl.fromTo(target, { opacity: 0, x: opt(o, "distance", 90) },
        { opacity: 1, x: 0, duration: opt(o, "duration", 0.7), ease: opt(o, "ease", "power4.out"),
          stagger: opt(o, "stagger", 0) }, at);
    },
    // RTL wipe: the left inset shrinks, so the reveal travels right -> left.
    // o.start (0..1) = share already revealed at `at`. Keep 0 for text: a partly
    // open wipe rests on cut words (post-render text safety blocks it). For a
    // text hook that must show at frame 0, use wordReveal instead.
    maskReveal: function (tl, target, at, o) {
      var hidden = Math.round((1 - opt(o, "start", 0)) * 100);
      tl.fromTo(target, { clipPath: "inset(0% 0% 0% " + hidden + "%)" },
        { clipPath: "inset(0% 0% 0% 0%)", duration: opt(o, "duration", 0.8), ease: opt(o, "ease", "power3.out") }, at);
    },
    // whole words appear one by one in DOM (reading) order; targets = the word
    // elements (e.g. "#h .w"). o.start = words already visible at `at` (frame-0
    // hooks use > 0). No word is ever cut: only opacity and a small rise.
    wordReveal: function (tl, targets, at, o) {
      var words = list(targets), shown = opt(o, "start", 0);
      if (shown > 0 && shown < 1) shown = Math.round(shown * words.length);
      var hidden = words.slice(shown);
      if (!hidden.length) return;
      tl.fromTo(hidden, { opacity: 0, y: opt(o, "distance", 14) },
        { opacity: 1, y: 0, duration: opt(o, "duration", 0.4), ease: opt(o, "ease", "power2.out"),
          stagger: opt(o, "stagger", 0.12) }, at);
    },
    // items appear one by one in DOM order (= reading order in RTL markup)
    staggerBuild: function (tl, targets, at, o) {
      tl.fromTo(list(targets), { opacity: 0, x: opt(o, "distance", 40) },
        { opacity: 1, x: 0, duration: opt(o, "duration", 0.5), ease: opt(o, "ease", "power3.out"),
          stagger: opt(o, "stagger", 0.14) }, at);
    },
    // horizontal rules draw from the right; vertical ones from the top
    lineDraw: function (tl, target, at, o) {
      var vertical = opt(o, "vertical", false);
      var from = vertical ? { scaleY: 0, transformOrigin: "50% 0%" } : { scaleX: 0, transformOrigin: "100% 50%" };
      var to = vertical ? { scaleY: 1 } : { scaleX: 1 };
      to.duration = opt(o, "duration", 0.6);
      to.ease = opt(o, "ease", "power2.inOut");
      tl.fromTo(target, from, to, at);
    },
    // the clip boundary is the cut: element is simply present
    hardCut: function (tl, target, at) {
      tl.set(target, { opacity: 1 }, at);
    }
  };

  // ------------------------------------------------------------ exits
  var exit = {
    fadeOut: function (tl, target, at, o) {
      tl.to(target, { opacity: 0, duration: opt(o, "duration", 0.35), ease: opt(o, "ease", "power2.in") }, at);
    },
    // continues the RTL wipe: the right inset grows
    maskOut: function (tl, target, at, o) {
      tl.fromTo(target, { clipPath: "inset(0% 0% 0% 0%)" },
        { clipPath: "inset(0% 100% 0% 0%)", duration: opt(o, "duration", 0.45), ease: opt(o, "ease", "power2.in") }, at);
    },
    hardCut: function () {}
  };

  // ------------------------------------------------------------ camera
  // Adapted from cinecode (MIT, (c) 2026 Sarp Yıldız) references/camera-moves.md.
  // Two-dimensional DOM vocabulary: size moves change scale, sweep moves
  // translate. A move applies to the scene's .camera wrapper, never to
  // .g-canvas or the Arabic text, so transforms never double and safe zones
  // never move. One primary move per scene, plus at most one secondary.
  var SIZE_RATE = { slow: 0.08, medium: 0.18, fast: 0.30 };   // scale change per second
  var SWEEP_SECONDS = { slow: 6, medium: 4.5, fast: 2.25 };  // seconds to cross the frame
  var EASE_NAMES = { linear: "none", "ease-in": "power2.in", "ease-out": "power2.out",
    "ease-in-out": "power2.inOut" };

  // cinecode inertia: 35% linear + 65% smoothstep (moving at frame 0 and at the cut)
  function inertia(p) { return 0.35 * p + 0.65 * p * p * (3 - 2 * p); }

  function speedName(o) {
    var s = opt(o, "speed", "slow");
    return SIZE_RATE[s] ? s : "slow";
  }
  function ease(o) {
    var e = opt(o, "ease", "inertia");
    if (typeof e === "function") return e;
    return e === "inertia" ? inertia : (EASE_NAMES[e] || "power2.inOut");
  }
  function sizeAmount(duration, o) {
    return opt(o, "amount", Math.min(0.5, SIZE_RATE[speedName(o)] * duration));
  }
  function sweepAmount(duration, o) {
    return Math.min(0.5, opt(o, "extent", duration / SWEEP_SECONDS[speedName(o)]));
  }
  // The scene's .camera wrapper; `target` may be the wrapper, the scene or a child.
  function cam(target) {
    var el = one(target);
    if (!el) return null;
    if (el.classList && el.classList.contains("camera")) return el;
    var scene = el.closest ? el.closest(".clip") : null;
    var wrap = (scene || el).querySelector ? (scene || el).querySelector(".camera") : null;
    if (!wrap && el.querySelector) wrap = el.querySelector(".camera");
    if (!wrap) console.warn("MS.camera: no .camera wrapper inside", target);
    return wrap;
  }
  function hash(i, seed) { var s = Math.sin(i * 127.1 + seed * 311.7) * 43758.5453; return s - Math.floor(s); }
  function noise(x, seed) {
    var i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f);
    return hash(i, seed) * (1 - u) + hash(i + 1, seed) * u;
  }

  var camera = {
    pushIn: function (tl, target, at, duration, o) {
      tl.fromTo(target, { scale: 1, transformOrigin: opt(o, "origin", "50% 50%") },
        { scale: opt(o, "scale", 1.06), duration: duration, ease: "none" }, at);
    },
    // camera travels out from the subject; the frame widens back to neutral
    pullBack: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var a = sizeAmount(duration, o || {});
      tl.fromTo(el, { scale: 1 + a }, { scale: 1, duration: duration, ease: ease(o) }, at);
    },
    // turns left/right: the picture slides opposite the camera (no parallax)
    pan: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var f = sweepAmount(duration, o || {});
      var sign = opt(o, "direction", "right") === "left" ? 1 : -1;
      tl.fromTo(el, { xPercent: 0 }, { xPercent: sign * f * 100, duration: duration, ease: ease(o) }, at);
    },
    // turns up/down: the picture slides down when the camera tilts up
    tilt: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var f = sweepAmount(duration, o || {});
      var sign = opt(o, "direction", "up") === "down" ? -1 : 1;
      tl.fromTo(el, { yPercent: 0 }, { yPercent: sign * f * 100, duration: duration, ease: ease(o) }, at);
    },
    // sideways travel, mostly with a subject
    truck: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var f = sweepAmount(duration, o || {});
      var sign = opt(o, "direction", "right") === "left" ? 1 : -1;
      tl.fromTo(el, { xPercent: 0 }, { xPercent: sign * f * 100, duration: duration, ease: ease(o) }, at);
    },
    // travels toward/away from the subject: scale and focus-point translate together
    dolly: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var dir = opt(o, "direction", "in");
      var a = sizeAmount(duration, o || {});
      var s0 = dir === "out" ? 1 + a : 1, s1 = dir === "out" ? 1 : 1 + a;
      var fx = opt(o, "focusX", 0.5) - 0.5, fy = opt(o, "focusY", 0.5) - 0.5;
      tl.fromTo(el, { scale: s0, xPercent: -fx * (s0 - 1) * 100, yPercent: -fy * (s0 - 1) * 100 },
        { scale: s1, xPercent: -fx * (s1 - 1) * 100, yPercent: -fy * (s1 - 1) * 100,
          duration: duration, ease: ease(o) }, at);
    },
    // focal length only: no translate, so the frame stays flat
    zoom: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var dir = opt(o, "direction", "in");
      var a = sizeAmount(duration, o || {});
      tl.fromTo(el, { scale: dir === "out" ? 1 + a : 1 },
        { scale: dir === "out" ? 1 : 1 + a, duration: duration, ease: ease(o) }, at);
    },
    // rises/descends: vertical translate plus a small coordinated scale
    crane: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var dir = opt(o, "direction", "up");
      var a = sizeAmount(duration, o || {}) * 0.4;
      var f = sweepAmount(duration, o || {});
      var s0 = dir === "up" ? 1 + a : 1, s1 = dir === "up" ? 1 : 1 + a;
      var y1 = dir === "down" ? -f * 100 : f * 100;
      tl.fromTo(el, { yPercent: 0, scale: s0 },
        { yPercent: y1, scale: s1, duration: duration, ease: ease(o) }, at);
    },
    // low-frequency seeded wobble; deterministic, never per-frame random jitter
    handheld: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var amount = opt(o, "amount", 1), seed = opt(o, "seed", 7);
      var amp = opt(o, "amplitude", 4), step = opt(o, "step", 0.1);
      var n = Math.max(1, Math.ceil(duration / step)), d = duration / n, keys = [{ x: 0, y: 0, rotation: 0 }];
      for (var i = 1; i <= n; i++) {
        var t = i * d;
        keys.push({
          x: amount * amp * (2 * noise(t * 1.1, seed) - 1),
          y: amount * amp * (2 * noise(t * 0.9, seed + 17) - 1),
          rotation: amount * 0.25 * (2 * noise(t * 0.8, seed + 31) - 1)
        });
      }
      tl.to(el, { keyframes: keys, duration: duration, ease: "none" }, at);
    },
    // focus jumps between two planes: blur leaves one element and lands on the other
    rackFocus: function (tl, target, at, duration, o) {
      o = o || {};
      var scene = one(target);
      var blur = opt(o, "blur", 6);
      var pick = function (v) {
        if (typeof v !== "string") return v;
        return (scene && scene.querySelector ? scene.querySelector(v) : null) || one(v);
      };
      var a = pick(opt(o, "from", null)), b = pick(opt(o, "to", null));
      if (!a || !b) { console.warn("MS.camera.rackFocus: needs o.from and o.to", target); return; }
      tl.fromTo(a, { filter: "blur(0px)" },
        { filter: "blur(" + blur + "px)", duration: duration, ease: ease(o) }, at);
      tl.fromTo(b, { filter: "blur(" + blur + "px)" },
        { filter: "blur(0px)", duration: duration, ease: ease(o) }, at);
    },
    // a fast push that lands hard; the loudest move in the vocabulary
    crashZoom: function (tl, target, at, duration, o) {
      var el = cam(target); if (!el) return;
      var a = opt(o, "amount", 0.35);
      tl.fromTo(el, { scale: 1 }, { scale: 1 + a, duration: duration, ease: ease(o) }, at);
    }
  };

  // ------------------------------------------------------------ screenshot choreography
  // Regions are fractions of the screenshot: [x, y, w, h] in 0..1.
  function parseRegion(value) {
    var p = String(value).split(",").map(parseFloat);
    return { x: p[0], y: p[1], w: p[2], h: p[3] };
  }

  // transform for .g-canvas (origin 0 0) that centers and fits a region
  function regionTransform(frame, region, fill) {
    var W = frame.clientWidth, H = frame.clientHeight;
    var s = Math.max(1, Math.min(1 / region.w, 1 / region.h) * (fill || 0.86));
    var cx = (region.x + region.w / 2) * W, cy = (region.y + region.h / 2) * H;
    var x = Math.min(0, Math.max(W - W * s, W / 2 - cx * s));
    var y = Math.min(0, Math.max(H - H * s, H / 2 - cy * s));
    return { scale: s, x: x, y: y };
  }

  var shot = {
    // position overlays (data-region / data-from + data-to) inside a .g-shot
    place: function (frameSel) {
      var frame = one(frameSel);
      var W = frame.clientWidth, H = frame.clientHeight;
      Array.prototype.forEach.call(frame.querySelectorAll("[data-region]"), function (node) {
        var r = parseRegion(node.getAttribute("data-region"));
        node.style.left = r.x * 100 + "%";
        node.style.top = r.y * 100 + "%";
        node.style.width = r.w * 100 + "%";
        node.style.height = r.h * 100 + "%";
      });
      Array.prototype.forEach.call(frame.querySelectorAll(".g-line[data-from][data-to]"), function (node) {
        var a = node.getAttribute("data-from").split(",").map(parseFloat);
        var b = node.getAttribute("data-to").split(",").map(parseFloat);
        var dx = (b[0] - a[0]) * W, dy = (b[1] - a[1]) * H;
        node.style.left = a[0] * 100 + "%";
        node.style.top = a[1] * 100 + "%";
        node.style.width = Math.sqrt(dx * dx + dy * dy) + "px";
        node.style.transform = "rotate(" + (Math.atan2(dy, dx) * 180 / Math.PI) + "deg)";
      });
    },
    // instant framing of one region
    cropTo: function (tl, frameSel, region, at, o) {
      var frame = one(frameSel);
      var t = regionTransform(frame, region, opt(o, "fill", 0.86));
      tl.set(frame.querySelector(".g-canvas"), { transformOrigin: "0 0", scale: t.scale, x: t.x, y: t.y }, at);
    },
    // animated move from the full view to one region
    zoomToDetail: function (tl, frameSel, region, at, duration, o) {
      var frame = one(frameSel);
      var t = regionTransform(frame, region, opt(o, "fill", 0.86));
      tl.fromTo(frame.querySelector(".g-canvas"), { transformOrigin: "0 0", scale: 1, x: 0, y: 0 },
        { scale: t.scale, x: t.x, y: t.y, duration: duration, ease: opt(o, "ease", "power3.inOut") }, at);
    },
    // move between two regions of the same screenshot
    panBetween: function (tl, frameSel, from, to, at, duration, o) {
      var frame = one(frameSel);
      var a = regionTransform(frame, from, opt(o, "fill", 0.86));
      var b = regionTransform(frame, to, opt(o, "fill", 0.86));
      tl.fromTo(frame.querySelector(".g-canvas"), { transformOrigin: "0 0", scale: a.scale, x: a.x, y: a.y },
        { scale: b.scale, x: b.x, y: b.y, duration: duration, ease: opt(o, "ease", "power2.inOut") }, at);
    },
    highlightBox: function (tl, boxSel, at, o) {
      tl.fromTo(boxSel, { opacity: 0, scale: 1.12 },
        { opacity: 1, scale: 1, duration: opt(o, "duration", 0.45), ease: opt(o, "ease", "back.out(1.6)") }, at);
    },
    spotlight: function (tl, spotSel, at, o) {
      tl.fromTo(spotSel, { opacity: 0 }, { opacity: 1, duration: opt(o, "duration", 0.5), ease: "power2.out" }, at);
    },
    calloutLine: function (tl, lineSel, at, o) {
      tl.fromTo(lineSel, { scaleX: 0 }, { scaleX: 1, duration: opt(o, "duration", 0.5), ease: "power2.out" }, at);
    }
  };

  // ------------------------------------------------------------ review attributes
  // Approved review operations only set attributes; this turns them into tweens.
  //   data-push-in="1.06" on a media element -> push_in across its scene
  function applyReviewAttributes(tl) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-push-in]"), function (node) {
      var scene = node.closest(".clip");
      if (!scene) return;
      var start = parseFloat(scene.getAttribute("data-start")) || 0;
      var duration = parseFloat(scene.getAttribute("data-duration")) || 0;
      if (duration > 0) camera.pushIn(tl, node, start, duration, { scale: parseFloat(node.getAttribute("data-push-in")) || 1.06 });
    });
  }

  root.MS = {
    enter: enter,
    exit: exit,
    camera: camera,
    shot: shot,
    parseRegion: parseRegion,
    regionTransform: regionTransform,
    applyReviewAttributes: applyReviewAttributes
  };
})(window);
