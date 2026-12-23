/**
 * @name DALIA-LightClient
 * @description Makes the League client lighter while Dalia runs: menus change
 * without their transitions or blurred backgrounds, decorations that loop
 * forever stay still, and nothing is animated during a game. Everything goes
 * back as it was when Dalia closes.
 */
(function lightClient() {
  const LOG_PREFIX = "[DALIA-LightClient]";
  const STORAGE_KEY = "dalia-light-client";
  const EXPERIENCE_URL = "/lol-settings/v1/local/lol-user-experience";
  // Dalia restarting, or a short cut of the connection, changes nothing
  const DISCONNECT_GRACE_MS = 15000;
  const GAME_PHASES = new Set(["GameStart", "InProgress"]);

  // Almost no duration rather than "transition: none": the client waits for the
  // end of some transitions (transitionend) to finish changing tab, and that
  // event never comes without a transition: the tab stays stuck.
  const LIGHT_CSS = `*, *::before, *::after {
    transition-duration: 0.01ms !important;
    backdrop-filter: none !important;
  }
  .pip-cta-loop-anim {
    animation-play-state: paused !important;
  }`;
  // Not Dalia's own button on the game screen: its click would look stuck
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
  const loops = new Set(); // looping videos seen playing
  const stilled = new WeakSet(); // those paused here, to play again after

  function isEnabled() {
    try {
      return localStorage.getItem(STORAGE_KEY) !== "off"; // on by default
    } catch {
      return true;
    }
  }

  // One sheet shared by the page and every component's shadow root: changing
  // it changes all of them at once, and emptying it undoes everything
  function adopt(root) {
    try {
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, sheet];
    } catch (error) {
      console.warn(`${LOG_PREFIX} Could not style a component`, error);
    }
  }

  // A looping video is a decoration (the League logo's plays on every screen):
  // even a tiny one makes the client draw its window again at every frame,
  // also when nobody looks at it. Videos that end are left alone: the client
  // waits for their end.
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

  // "playing" rather than "play": paused before it starts, the client's own
  // play() would fail. Media events don't leave a shadow root: one listener each
  function watchVideos(root) {
    root.addEventListener("playing", ({ target }) => {
      if (target.tagName !== "VIDEO" || !target.loop) return;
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
    // Dalia only tells the changes of phase: the current one is the client's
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

  // Used by DALIA-SettingsPanel
  const api = {
    isEnabled,
    setEnabled(enabled) {
      localStorage.setItem(STORAGE_KEY, enabled ? "on" : "off");
      refresh();
    },
    // League's own setting: the client's window closes during the game and
    // comes back after it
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
    // Before the client builds its components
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
