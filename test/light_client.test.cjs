"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const PLUGINS = path.join(__dirname, "..", "Pengu Loader", "plugins");
const tick = () => new Promise((resolve) => setImmediate(resolve));

function startLightClient({ phase = "Lobby", stored = {} } = {}) {
  const env = { subs: {}, timers: new Map(), patches: [], sheets: [], stored, settings: { closeLeagueClientDuringGame: false } };
  let nextTimer = 1;
  class Element {
    attachShadow() { return { adoptedStyleSheets: ["component's own"], addEventListener: (type, cb) => { env.shadow = { type, cb }; } }; }
  }
  env.Element = Element;
  const context = {
    console: { log() {}, warn() {} },
    Element,
    CSSStyleSheet: class {
      constructor() { this.css = ""; env.sheets.push(this); }
      replaceSync(css) { this.css = css; }
    },
    document: { adoptedStyleSheets: [], addEventListener() {} },
    localStorage: { getItem: (k) => env.stored[k] ?? null, setItem: (k, v) => { env.stored[k] = v; } },
    setTimeout: (fn, ms) => { env.timers.set(nextTimer, { fn, ms }); return nextTimer++; },
    clearTimeout: (id) => env.timers.delete(id),
    fetch: async (url, options) => {
      if (url.includes("gameflow-phase")) return { ok: true, json: async () => phase };
      if (options?.method === "PATCH") {
        const body = JSON.parse(options.body);
        env.patches.push(body);
        Object.assign(env.settings, body.data);
        return { ok: true };
      }
      return { ok: true, json: async () => ({ data: { ...env.settings }, schemaVersion: 3 }) };
    },
  };
  context.window = context;
  context.__daliaBridge = {
    subscribe: (type, cb) => { env.subs[type] = cb; },
    onReady: (cb) => { env.ready = cb; },
    onDisconnect: (cb) => { env.lost = cb; },
  };
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(path.join(PLUGINS, "DALIA-LightClient", "index.js"), "utf8"), context);
  env.css = () => env.sheets[0].css;
  env.api = context.__daliaLightClient;
  env.document = context.document;
  return env;
}

test("the client is lighter only while Dalia is connected", async () => {
  const env = startLightClient();
  assert.equal(env.css(), "", "nothing before Dalia connects");
  env.ready();
  await tick();
  assert.match(env.css(), /transition-duration/);
  assert.doesNotMatch(env.css(), /transition:\s*none/, "the client waits for transitionend");

  env.lost();
  assert.match(env.css(), /transition-duration/, "a short cut changes nothing");
  const [[, { fn, ms }]] = env.timers;
  assert.equal(ms, 15000);
  fn();
  assert.equal(env.css(), "", "Dalia closed: the client is as it was");
});

test("a reconnection before the delay keeps it on", () => {
  const env = startLightClient();
  env.ready();
  env.lost();
  env.ready();
  assert.equal(env.timers.size, 0);
  assert.notEqual(env.css(), "");
});

test("animations are paused during the game only, also when Dalia starts in it", async () => {
  const everything = /\*::after \{\s*animation-play-state: paused/;
  const env = startLightClient({ phase: "InProgress" });
  env.ready();
  await tick();
  await tick();
  assert.match(env.css(), everything);
  env.subs["phase-change"]({ phase: "EndOfGame" });
  assert.doesNotMatch(env.css(), everything, "only the endless decorations");
});

test("every component shares the sheet and keeps its own styles", () => {
  const env = startLightClient();
  const root = new env.Element().attachShadow({ mode: "open" });
  assert.deepEqual([...root.adoptedStyleSheets], ["component's own", env.sheets[0]]);
  assert.deepEqual([...env.document.adoptedStyleSheets], [env.sheets[0]]);
});

test("looping videos stay still while it is on, videos that end play", () => {
  const env = startLightClient();
  new env.Element().attachShadow({ mode: "open" });
  const video = (loop, name = "") => ({
    tagName: "VIDEO", loop, paused: false, isConnected: true, classList: { contains: (other) => other === name },
    pause() { this.paused = true; },
    play() { this.paused = false; return Promise.resolve(); },
  });
  const runTimers = () => { for (const [id, t] of env.timers) { env.timers.delete(id); t.fn(); } };
  const logo = video(true);
  const intro = video(false);
  assert.equal(env.shadow.type, "playing");
  for (const target of [logo, intro]) env.shadow.cb({ target });
  runTimers();
  assert.equal(logo.paused, false, "nothing before Dalia connects");
  env.ready();
  assert.equal(logo.paused, true);
  assert.equal(intro.paused, false, "the client waits for its end");
  const later = video(true);
  env.shadow.cb({ target: later });
  runTimers();
  assert.equal(later.paused, true, "also those that start after");
  const background = video(true, "dalia-background");
  env.shadow.cb({ target: background });
  runTimers();
  assert.equal(background.paused, false, "Dalia's own background keeps moving");
  const ownPause = video(true);
  env.shadow.cb({ target: ownPause });
  ownPause.pause();
  runTimers();
  env.api.setEnabled(false);
  assert.equal(logo.paused, false, "they play again once off");
  assert.equal(ownPause.paused, true, "but not one the client paused itself");
});

test("the option turns it off at once and is remembered", () => {
  const env = startLightClient();
  env.ready();
  env.api.setEnabled(false);
  assert.equal(env.css(), "");
  const next = startLightClient({ stored: env.stored });
  next.ready();
  assert.equal(next.css(), "");
});

test("closing the client during games is League's own setting, changed only when asked", async () => {
  const env = startLightClient();
  env.ready();
  await tick();
  assert.deepEqual(env.patches, []);
  await env.api.setClosesDuringGame(true);
  assert.deepEqual(env.patches, [{ schemaVersion: 3, data: { closeLeagueClientDuringGame: true } }]);
  assert.equal(await env.api.closesDuringGame(), true);
});

for (const plugin of ["DALIA-UI", "DALIA-ChromaWheel", "DALIA-FormsWheel", "DALIA-SkinMonitor"]) {
  test(`${plugin} scans a burst of 500 changes twice`, () => {
    const source = fs.readFileSync(path.join(PLUGINS, plugin, "index.js"), "utf8");
    const helper = /const SCAN_GAP_MS[\s\S]*?return request;\n\s*\}\n/.exec(source)[0];
    let now = 1000;
    let scans = 0;
    let pending = null;
    const context = {
      Date: { now: () => now }, scan: () => { scans += 1; },
      setTimeout: (fn) => { pending = fn; return 1; }, clearTimeout: () => { pending = null; },
    };
    vm.createContext(context);
    vm.runInContext(`${helper}; this.request = spaced(scan);`, context);
    for (let i = 0; i < 500; i++) context.request();
    assert.equal(scans, 1, "the first change is scanned at once");
    now += 50;
    pending();
    assert.equal(scans, 2, "and the last ones are not missed");
    context.request();
    context.request.cancel();
    assert.equal(pending, null, "nothing is left once stopped");
    assert.match(source, /new MutationObserver\((requestScan|requestSkinReport)\)/);
  });
}
