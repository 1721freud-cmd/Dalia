/**
 * @name DALIA-I18n
 * @description Language of Dalia's menus: the League client's, else English
 */
(function initDaliaI18n() {
  const LOG_PREFIX = "[DALIA-I18n]";
  const CACHE_KEY = "dalia_i18n";
  const EVENT_CHANGED = "dalia-i18n-changed";

  // Texts are keyed by their English version, which is also the fallback
  let state = { language: "en", direction: "ltr", strings: {} };

  function format(text, vars) {
    if (!vars) return text;
    return text.replace(/\{(\w+)\}/g, (match, key) => (key in vars ? String(vars[key]) : match));
  }

  function t(text, vars) {
    if (typeof text !== "string") return text;
    const translated = state.strings[text];
    return format(typeof translated === "string" && translated ? translated : text, vars);
  }

  function apply(next, announce) {
    if (!next || typeof next !== "object" || typeof next.strings !== "object") return;
    const stringsChanged = JSON.stringify(next.strings) !== JSON.stringify(state.strings);
    const changed =
      next.language !== state.language ||
      stringsChanged;
    state = {
      language: next.language || "en",
      direction: next.direction === "rtl" ? "rtl" : "ltr",
      strings: next.strings || {},
    };
    if (changed && announce) {
      window.dispatchEvent(new CustomEvent(EVENT_CHANGED, { detail: { language: state.language } }));
    }
  }

  // Last loaded texts, so menus built before Dalia answers already speak the language
  try {
    const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
    if (cached) apply(cached, false);
  } catch (e) {
    // no cache yet
  }

  async function load() {
    const bridge = window.__daliaBridge;
    if (!bridge || !bridge.port) return;
    try {
      const response = await fetch(`http://127.0.0.1:${bridge.port}/i18n`, { cache: "no-store" });
      if (!response.ok) return;
      const next = await response.json();
      apply(next, true);
      localStorage.setItem(CACHE_KEY, JSON.stringify(state));
    } catch (e) {
      console.warn(`${LOG_PREFIX} Could not load the menu language:`, e);
    }
  }

  window.DaliaI18n = Object.freeze({
    t,
    get language() { return state.language; },
    get direction() { return state.direction; },
    reload: load,
    onChange(callback) {
      const listener = (event) => callback(event.detail);
      window.addEventListener(EVENT_CHANGED, listener);
      return () => window.removeEventListener(EVENT_CHANGED, listener);
    },
  });

  // Load once the bridge is up, again whenever it reconnects or the language changes
  let attached = false;
  const attach = () => {
    const bridge = window.__daliaBridge;
    if (!bridge) {
      setTimeout(attach, 250);
      return;
    }
    if (attached) return;
    attached = true;
    bridge.subscribe("language-changed", load);
    // onReady fires now if connected, then on every reconnect
    if (typeof bridge.onReady === "function") bridge.onReady(load);
    else load();
  };
  attach();
})();
