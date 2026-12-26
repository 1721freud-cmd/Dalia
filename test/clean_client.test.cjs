const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function backgroundVideo() {
  return {
    paused: true,
    hasAttribute(name) { return this[name] !== undefined; },
    setAttribute(name, value) { this[name] = value; },
    removeAttribute(name) { this[name] = undefined; },
    load() { this.paused = true; },
    play() { this.paused = false; return Promise.resolve(); },
  };
}

function start(phase = "None", stored = {}) {
  const env = { css: "", listeners: {}, bridge: {} };
  const document = {
    adoptedStyleSheets: ["already there"],
    querySelector: () => ({ prepend: (added) => { env.background = added; } }),
    createElement: () => backgroundVideo(),
    addEventListener: (type, listener) => { env.listeners[type] = listener; },
  };
  let first = null;
  class CSSStyleSheet {
    constructor() { first = first || this; }
    replaceSync(css) { this.css = css; if (this === first) env.css = css; }
  }
  class Element { attachShadow() { return { adoptedStyleSheets: [] }; } }
  env.Element = Element;
  const file = path.join(__dirname, "..", "Pengu Loader", "plugins", "DALIA-CleanClient", "index.js");
  vm.runInNewContext(fs.readFileSync(file, "utf8"), {
    document,
    CSSStyleSheet,
    Element,
    setTimeout,
    localStorage: { getItem: (key) => stored[key] ?? null, setItem: (key, value) => { stored[key] = value; } },
    window: env.window = { __daliaBridge: { subscribe: (type, listener) => { env.bridge[type] = listener; } } },
    fetch: async () => ({ ok: true, json: async () => phase }),
  });
  return Object.assign(env, { document });
}

function video(insideHome) {
  const v = { tagName: "VIDEO", paused: false, closest: () => (insideHome ? {} : null), pause() { v.paused = true; } };
  return v;
}

test("hides the news and the unused tabs, and keeps the other style sheets", () => {
  const env = start();
  for (const name of ["#activity-center", ".parties-background", "index_loading_div", ".invite-info-panel-container", ".custom-root .parties-invite-info-panel", ".achievement-token-container,", ".lobby-banner .position-icons-container", ".no-friends", "menu_item_TFT", "menu_item_navbar_demacia"]) assert.ok(env.css.includes(name));
  assert.ok(!env.css.includes("menu_item_navbar_league"));
  assert.strictEqual(env.document.adoptedStyleSheets.length, 2);
});

test("the version reads 17FREUD and the friends' groups have no background", () => {
  const { css } = start();
  assert.match(css, /\.version-bar-container::after \{\s*content: "17FREUD";/);
  assert.match(css, /\.group-header:not\(:hover\) \{\s*background: none !important;/);
});

test("only the videos of the home screen are stopped", () => {
  const { listeners } = start();
  const home = video(true);
  const other = video(false);
  listeners.playing({ target: home });
  listeners.playing({ target: other });
  assert.ok(home.paused);
  assert.ok(!other.paused);
});

test("the background is blurred, still during a game and moves again after it", () => {
  const env = start();
  const moves = () => env.background.src?.endsWith("/background-blur.webm") && !env.background.paused;
  assert.ok(moves());
  env.bridge["phase-change"]({ phase: "InProgress" });
  assert.ok(env.background.src === undefined && env.background.paused, "the video is not kept loaded");
  assert.ok(env.background.poster.endsWith("/background-blur.jpg"));
  env.bridge["phase-change"]({ phase: "EndOfGame" });
  assert.ok(moves());
});

test("the background can be stopped, and stays stopped", () => {
  const stored = {};
  const env = start("None", stored);
  env.window.__daliaBackground.setMoving(false);
  assert.ok(env.background.src === undefined && env.background.paused);
  env.bridge["phase-change"]({ phase: "EndOfGame" });
  assert.ok(env.background.paused, "also after a game");
  const again = start("None", stored);
  assert.strictEqual(again.window.__daliaBackground.isMoving(), false);
  assert.ok(again.background.paused, "also when the client opens again");
  again.window.__daliaBackground.setMoving(true);
  assert.ok(!again.background.paused);
});

test("a window made again during a game starts still", async () => {
  const env = start("InProgress");
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(env.background.src === undefined && env.background.paused);
});

test("only the lobby's players lose their banner", () => {
  const { Element } = start();
  const rootOf = (localName) => Object.assign(new Element(), { localName }).attachShadow({ mode: "open" });
  const [sheet] = rootOf("lol-regalia-parties-v2-element").adoptedStyleSheets;
  assert.ok(sheet.css.includes(".regalia-parties-v2-banner-backdrop"));
  assert.strictEqual(rootOf("lol-regalia-profile-v2-element").adoptedStyleSheets.length, 0);
});

test("the loader's notices are not shown", () => {
  const { Element } = start();
  const root = Object.assign(new Element(), { localName: "div", id: "pengu-root" }).attachShadow({ mode: "open" });
  assert.strictEqual(root.adoptedStyleSheets.length, 1);
  assert.ok(root.adoptedStyleSheets[0].css.includes("div:has(> style)"));
});
