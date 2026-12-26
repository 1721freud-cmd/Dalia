(function cleanClient() {
  const FOLDER = "https://plugins/DALIA-CleanClient";
  const STORAGE_KEY = "dalia-moving-background";
  const GAME_PHASES = new Set(["GameStart", "InProgress"]);

  const HIDDEN_CSS = `#activity-center,
  div[id^="index_loading_div"],
  .parties-view .parties-background,
  .v2-banner-placeholder .placeholder-invited-container,
  .parties-view .invite-info-panel-container,
  .custom-root .parties-invite-info-panel,
  .parties-view .achievement-token-container,
  .parties-view .lobby-banner .position-icons-container,
  .lol-social-roster .no-friends,
  .main-navigation-menu-item.menu_item_TFT,
  .main-navigation-menu-item.menu_item_navbar_tft,
  .main-navigation-menu-item.menu_item_navbar_demacia,
  .left-nav-menu .deep-links-promo,
  .lol-social-version-bar .version-bar-container > span {
    display: none !important;
  }
  .lol-social-version-bar .version-bar-container {
    font-size: 0 !important;
  }
  .lol-social-version-bar .version-bar-container::after {
    content: "17FREUD";
    font-size: 11px;
  }
  .lol-social-roster-group:not(.drop-available) .group:not(.unread) .group-header:not(:hover) {
    background: none !important;
  }`;
  const BACKGROUND_CSS = `html {
    background: #010a13 !important;
  }
  body {
    background: none !important;
  }
  #rcp-fe-viewport-root {
    background: linear-gradient(rgba(1, 10, 19, 0.45), rgba(1, 10, 19, 0.45)) !important;
  }
  .dalia-background {
    position: absolute;
    top: 0;
    left: 0;
    z-index: -1;
    width: 100%;
    height: 100%;
    object-fit: cover;
    pointer-events: none;
  }
  .activity-center-application,
  .rcp-fe-viewport-sidebar,
  .lol-social-sidebar {
    background: none !important;
  }`;

  const sheet = new CSSStyleSheet();
  sheet.replaceSync(HIDDEN_CSS + BACKGROUND_CSS);
  const video = document.createElement("video");
  video.className = "dalia-background";
  video.muted = true;
  video.loop = true;
  video.poster = `${FOLDER}/background-blur.jpg`;
  let inGame = false;

  function isMoving() {
    try {
      return localStorage.getItem(STORAGE_KEY) !== "off";
    } catch {
      return true;
    }
  }

  function showBackground() {
    if (inGame || !isMoving()) {
      video.removeAttribute("src");
      video.load();
      return;
    }
    if (!video.hasAttribute("src")) video.setAttribute("src", `${FOLDER}/background-blur.webm`);
    video.play().catch(() => {});
  }

  function addBackground() {
    const root = document.querySelector("#rcp-fe-viewport-root");
    if (!root) {
      setTimeout(addBackground, 50);
      return;
    }
    root.prepend(video);
    showBackground();
  }

  function setPhase(phase) {
    if (!phase) return;
    inGame = GAME_PHASES.has(phase);
    showBackground();
  }

  function waitForBridge() {
    if (!window.__daliaBridge) {
      setTimeout(waitForBridge, 250);
      return;
    }
    window.__daliaBridge.subscribe("phase-change", (data) => setPhase(data && data.phase));
  }

  window.__daliaBackground = {
    isMoving,
    setMoving(moving) {
      localStorage.setItem(STORAGE_KEY, moving ? "on" : "off");
      showBackground();
    },
  };
  addBackground();
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];

  const bannerSheet = new CSSStyleSheet();
  bannerSheet.replaceSync(`.regalia-parties-v2-banner-backdrop {
    visibility: hidden !important;
  }`);
  const noticeSheet = new CSSStyleSheet();
  noticeSheet.replaceSync("div:has(> style) { display: none !important; }");
  const attachShadow = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (options) {
    const root = attachShadow.call(this, options);
    if (this.localName === "lol-regalia-parties-v2-element") {
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, bannerSheet];
    } else if (this.id === "pengu-root") {
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, noticeSheet];
    }
    return root;
  };

  document.addEventListener("playing", ({ target }) => {
    if (target.tagName === "VIDEO" && target.closest("#activity-center, .parties-background")) target.pause();
  }, true);

  fetch("/lol-gameflow/v1/gameflow-phase")
    .then((response) => (response.ok ? response.json() : null))
    .then(setPhase)
    .catch(() => {});
  waitForBridge();
})();
