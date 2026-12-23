const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const plugin = (name) =>
  fs.readFileSync(path.join(__dirname, "..", "Pengu Loader", "plugins", name, "index.js"), "utf8").replaceAll("\r\n", "\n");
const cut = (source, start) => {
  const from = source.indexOf(start);
  assert.notStrictEqual(from, -1, start);
  return source.slice(from, source.indexOf("\n  }\n", from) + 4);
};

test("what the program does cannot be ticked while it is closed", () => {
  const elements = {
    "appear-offline-checkbox": {}, "auto-accept-checkbox": {}, "dalia-closed-notice": { style: {} },
  };
  const update = (bridge) => new Function("bridge", "document",
    `${cut(plugin("DALIA-SettingsPanel"), "  function updateProgramOptions()")}; updateProgramOptions();`
  )(bridge, { getElementById: (id) => elements[id] || null });
  for (const bridge of [null, { ready: false }]) {
    update(bridge);
    assert.strictEqual(elements["appear-offline-checkbox"].disabled, true);
    assert.strictEqual(elements["auto-accept-checkbox"].disabled, true);
    assert.strictEqual(elements["dalia-closed-notice"].style.display, "");
  }
  update({ ready: true });
  assert.strictEqual(elements["appear-offline-checkbox"].disabled, false);
  assert.strictEqual(elements["auto-accept-checkbox"].disabled, false);
  assert.strictEqual(elements["dalia-closed-notice"].style.display, "none");
});

test("one Dalia tab is added to the menu on the left", () => {
  const items = [];
  const menu = {
    appendChild: (item) => items.push(item),
    querySelector: () => items.find((item) => item.className.includes("menu_item_Golden Dalia")) || null,
  };
  const inject = new Function("document", "attachGoldenDaliaListeners", "log",
    `${cut(plugin("DALIA-UI"), "  function injectGoldenDaliaNavItem()")}; return injectGoldenDaliaNavItem;`
  )({
    querySelector: (selector) => (selector === ".left-nav-menu" ? menu : null),
    createElement: () => ({}),
  }, () => {}, { info() {} });
  assert.ok(inject() && inject());
  assert.strictEqual(items.length, 1);
  assert.strictEqual(items[0].textContent, "Dalia");
});
