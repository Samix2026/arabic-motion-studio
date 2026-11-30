// Node harness for lib/world.js: fake DOM + recording GSAP, no browser.
// Usage: node world_harness.js <path/to/world.js> <scenario>
// Prints a JSON record of every timeline call.
"use strict";
const fs = require("fs");
const vm = require("vm");

const [, , worldPath, scenario] = process.argv;

function el(name, rect) {
  return { name, style: {}, clientWidth: 1080, clientHeight: 1920,
    getBoundingClientRect: () => rect || { left: 0, top: 0, width: 0, height: 0 } };
}
// World origin sits at screen (540, 960); place "#shop" is 200x100 centered at
// world (300, -400) under mount scale 2 -> screen center (1140, 160), size 400x200.
const world = el("world", { left: 540, top: 960, width: 0, height: 0 });
const pivot = el("pivot");
const view = el("view");
const shop = el("shop", { left: 940, top: 60, width: 400, height: 200 });
view.querySelector = (s) => (s === ".ms-world-pivot" ? pivot : s === ".ms-world" ? world : null);
const nodes = { "#view": view, "#shop": shop };

const calls = [];
function rec(kind) {
  return (target, vars, at) => calls.push({ kind, target: target.name, vars: JSON.parse(JSON.stringify(vars)), at });
}
// Text leaves for the edge-fade scenario: the view is 1080 wide, margin 64
// (100/1920 of the width, plus 8), fade band 24.
function leaf(name, rect) {
  const n = el(name, rect);
  n.firstChild = { nodeType: 3, nodeValue: name, nextSibling: null };
  n.contains = () => false;
  return n;
}
const texts = [leaf("inside", { left: 400, top: 500, right: 600, bottom: 560, width: 200, height: 60 }),
               leaf("band", { left: 76, top: 500, right: 276, bottom: 560, width: 200, height: 60 }),
               leaf("cut", { left: 30, top: 500, right: 230, bottom: 560, width: 200, height: 60 }),
               leaf("below", { left: 400, top: 1900, right: 600, bottom: 1960, width: 200, height: 60 })];
const sandbox = {
  document: { querySelector: (s) => nodes[s] || null },
  gsap: { set: (t, v) => calls.push({ kind: "now", target: t.name, vars: v }) },
  Math, JSON, Object, Error,
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(worldPath, "utf8"), sandbox);
const W = sandbox.MS.world;
const tl = { set: rec("set"), to: rec("to") };
let renders = 0;
tl.render = function () { renders++; return this; };

const scenarios = {
  move() {
    W.mount(tl, "#view", { x: 10, y: 20, scale: 1.5 });
    W.moveTo(tl, "#view", 2, { x: 300, y: -400, scale: 0.6 });
  },
  whip() {
    W.mount(tl, "#view", {});
    W.whipTo(tl, "#view", 5, { x: 100 });
  },
  focus() {
    W.mount(tl, "#view", { scale: 2 });
    W.focus(tl, "#view", 3, { target: "#shop", fill: 0.5 });
  },
  dive() {
    W.mount(tl, "#view", {});
    W.dive(tl, "#view", 4, { peak: 5, duration: 1, toX: 900, toY: 50, toScale: 1.2 });
  },
  shake() {
    W.mount(tl, "#view", {});
    W.shake(tl, "#view", 1, { duration: 0.4, amp: 10 });
  },
  fade() {
    view.getBoundingClientRect = () => ({ left: 0, top: 0, right: 1080, bottom: 1920, width: 1080, height: 1920 });
    world.querySelectorAll = () => texts;
    W.mount(tl, "#view", {});
    const atMount = texts.map((t) => [t.style.filter || "", t.style.visibility || ""]);
    texts[2].getBoundingClientRect = () => ({ left: 400, top: 500, right: 600, bottom: 560, width: 200, height: 60 });
    tl.render(1);
    calls.push({ kind: "fade", atMount, afterRender: texts.map((t) => [t.style.filter || "", t.style.visibility || ""]),
                 renders });
  },
  unmounted() {
    try { W.moveTo(tl, "#nope", 1, { x: 1 }); } catch (e) { calls.push({ kind: "error", message: e.message }); }
  },
};
scenarios[scenario]();
process.stdout.write(JSON.stringify({ calls, mountStyle: { view: view.style, pivot: pivot.style, world: world.style } }));
