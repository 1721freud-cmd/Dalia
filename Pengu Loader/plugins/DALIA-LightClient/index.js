(function lightClient() {
  const LOG_PREFIX = "[DALIA-LightClient]";
  const STORAGE_KEY = "dalia-light-client";
  const EXPERIENCE_URL = "/lol-settings/v1/local/lol-user-experience";
  const DISCONNECT_GRACE_MS = 15000;
  const GAME_PHASES = new Set(["GameStart", "InProgress"]);

  const LIGHT_CSS = `*, *::before, *::after {
    transition-duration: 0.01ms !important;
    backdrop-filter: none !important;
  }
  .pip-cta-loop-anim {
    animation-play-state: paused !important;
  }`;
  const IN_GAME_CSS = `*, *::before, *::after {
    animation-play-state: paused !important;
  }
  :host(.dalia-pause-injection) * {
    animation-play-state: running !important;
  }`;

  let connected = false;
  let inGame = false;
  let disconnectTimer = null;
  let applied = "";
  let sheet = null;
  const loops = new Set();
  const stilled = new WeakSet();

  function isEnabled() {
    try {
      return localStorage.getItem(STORAGE_KEY) !== "off";
    } catch {
      return true;
    }
  }

  function adopt(root) {
    try {
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, sheet];
    } catch (error) {
      console.warn(`${LOG_PREFIX} Could not style a component`, error);
    }
  }

  function updateLoops() {
    for (const video of loops) {
      if (!video.isConnected) {
        loops.delete(video);
      } else if (applied) {
        if (video.paused) continue;
        stilled.add(video);
        video.pause();
      } else if (stilled.delete(video)) {
        video.play().catch(() => {});
      }
    }
  }

  function watchVideos(root) {
    root.addEventListener("playing", ({ target }) => {
      if (target.tagName !== "VIDEO" || !target.loop || target.classList.contains("dalia-background")) return;
      loops.add(target);
      setTimeout(updateLoops, 0);
    }, true);
  }

  function refresh() {
    const css = connected && isEnabled() ? LIGHT_CSS + (inGame ? IN_GAME_CSS : "") : "";
    if (css === applied) return;
    applied = css;
    sheet.replaceSync(css);
    updateLoops();
    console.log(`${LOG_PREFIX} ${css ? "on" : "off"}${css && inGame ? " (in game)" : ""}`);
  }

  function setPhase(phase) {
    if (!phase) return;
    inGame = GAME_PHASES.has(phase);
    refresh();
  }

  function onConnected() {
    clearTimeout(disconnectTimer);
    disconnectTimer = null;
    connected = true;
    refresh();
    fetch("/lol-gameflow/v1/gameflow-phase")
      .then((response) => (response.ok ? response.json() : null))
      .then(setPhase)
      .catch(() => {});
  }

  function onDisconnected() {
    if (disconnectTimer) return;
    disconnectTimer = setTimeout(() => {
      disconnectTimer = null;
      connected = false;
      refresh();
    }, DISCONNECT_GRACE_MS);
  }

  function experienceSettings() {
    return fetch(EXPERIENCE_URL).then((response) => {
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json();
    });
  }

  const api = {
    isEnabled,
    setEnabled(enabled) {
      localStorage.setItem(STORAGE_KEY, enabled ? "on" : "off");
      refresh();
    },
    closesDuringGame() {
      return experienceSettings().then((settings) => Boolean(settings?.data?.closeLeagueClientDuringGame));
    },
    async setClosesDuringGame(closes) {
      const { schemaVersion } = await experienceSettings();
      const response = await fetch(EXPERIENCE_URL, {
        method: "PATCH",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ schemaVersion, data: { closeLeagueClientDuringGame: closes } }),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
    },
  };

  function waitForBridge() {
    if (!window.__daliaBridge) {
      setTimeout(waitForBridge, 250);
      return;
    }
    const bridge = window.__daliaBridge;
    bridge.subscribe("phase-change", (data) => setPhase(data && data.phase));
    bridge.onReady(onConnected);
    bridge.onDisconnect(onDisconnected);
  }

  try {
    sheet = new CSSStyleSheet();
    const attachShadow = Element.prototype.attachShadow;
    Element.prototype.attachShadow = function (options) {
      const root = attachShadow.call(this, options);
      adopt(root);
      watchVideos(root);
      return root;
    };
    adopt(document);
    watchVideos(document);
  } catch (error) {
    console.warn(`${LOG_PREFIX} Not supported by this client`, error);
    return;
  }
  window.__daliaLightClient = api;
  waitForBridge();
})();
