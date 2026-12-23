// DALIA-CleanClient hides the home screen's news and stops only their videos
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

function start(phase = "None") {
  const env = { css: "", listeners: {}, bridge: {}, tab: new Set(["active"]) };
  const tab = { hasAttribute: (name) => env.tab.has(name) };
  const document = {
    adoptedStyleSheets: ["already there"],
    querySelector: () => ({ querySelector: () => tab }),
    addEventListener: (type, listener) => { env.listeners[type] = listener; },
  };
  let first = null; // the page's sheet is the first one made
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
    Image: class {},
    MutationObserver: class {
      constructor(changed) { env.tabChanged = changed; }
      observe() {}
    },
    setTimeout,
    window: { __daliaBridge: { subscribe: (type, listener) => { env.bridge[type] = listener; } } },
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
  for (const name of ["#activity-center", ".parties-background", "index_loading_div", ".invite-info-panel-container", ".custom-root .parties-invite-info-panel", ".achievement-token-container.empty", ".lobby-banner.local .position-icons-container", ".no-friends", "menu_item_TFT", "menu_item_navbar_demacia"]) assert.ok(env.css.includes(name));
  assert.ok(!env.css.includes("menu_item_navbar_league"));
  assert.strictEqual(env.document.adoptedStyleSheets.length, 2);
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

test("the background is still during a game and moves again after it", () => {
  const env = start();
  assert.ok(env.css.includes("background.gif"));
  env.bridge["phase-change"]({ phase: "InProgress" });
  assert.ok(env.css.includes("background-still.jpg") && !env.css.includes("background.gif"));
  assert.ok(env.css.includes("#activity-center"), "the news stay hidden");
  env.bridge["phase-change"]({ phase: "EndOfGame" });
  assert.ok(env.css.includes("background.gif"));
});

test("a window made again during a game starts still", async () => {
  const env = start("InProgress");
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(env.css.includes("background-still.jpg"));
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

test("the background is blurred everywhere but on the LoL tab", () => {
  const env = start();
  const go = (...marks) => { env.tab = new Set(marks); env.tabChanged(); };
  assert.ok(env.css.includes("/background.gif"));
  go();
  assert.ok(env.css.includes("/background-blur.gif"));
  env.bridge["phase-change"]({ phase: "InProgress" });
  assert.ok(env.css.includes("/background-blur-still.jpg"));
  env.bridge["phase-change"]({ phase: "None" });
  go("daliaLastActive"); // Dalia's menu open over the home screen
  assert.ok(env.css.includes("/background.gif"));
  go("active");
  assert.ok(env.css.includes("/background.gif"));
});
