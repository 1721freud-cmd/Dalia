/**
 * @name DALIA-CleanClient
 * @description A clean client from the moment it opens: the home screen without
 * its news, offers and video, the top bar without the TFT and Classic tabs, and
 * one moving background behind every screen, blurred on all but the home screen.
 * The loading screen, with the loader's picture and name, is not shown.
 * The lobby has no Progress / Invited panel, and its players no banner behind
 * their icon and name, nor empty places for challenge tokens. The player's
 * own positions are only shown where they are chosen, next to Find Match. An empty friends list says nothing.
 * All of it is only hidden: the client keeps working as usual underneath.
 */
(function cleanClient() {
  const FOLDER = "https://plugins/DALIA-CleanClient";
  const GAME_PHASES = new Set(["GameStart", "InProgress"]);

  // .parties-background: the map's landscape in the lobby and the game modes
  const HIDDEN_CSS = `#activity-center,
  div[id^="index_loading_div"],
  .parties-view .parties-background,
  .parties-view .invite-info-panel-container,
  .custom-root .parties-invite-info-panel,
  .parties-view .achievement-token-container.empty,
  .parties-view .lobby-banner.local .position-icons-container,
  .lol-social-roster .no-friends,
  .main-navigation-menu-item.menu_item_TFT,
  .main-navigation-menu-item.menu_item_navbar_tft,
  .main-navigation-menu-item.menu_item_navbar_demacia,
  .left-nav-menu .deep-links-promo {
    display: none !important;
  }`;
  // The dark layer over the image keeps the names and menus readable
  const backgroundCss = (image) => `#rcp-fe-viewport-root {
    background: linear-gradient(rgba(1, 10, 19, 0.45), rgba(1, 10, 19, 0.45)),
      url("${FOLDER}/${image}") center / cover no-repeat #010a13 !important;
  }
  .activity-center-application,
  .rcp-fe-viewport-sidebar,
  .lol-social-sidebar {
    background: none !important;
  }`;

  const sheet = new CSSStyleSheet();
  let shown = "";

  let inGame = false;
  let atHome = true;

  // During a game the image stays still: moving, the client draws all the time.
  // The blurred images are small files made beforehand: a CSS blur would be
  // worked out again for every frame
  function showBackground() {
    const image = `background${atHome ? "" : "-blur"}${inGame ? "-still.jpg" : ".gif"}`;
    if (image === shown) return;
    shown = image;
    sheet.replaceSync(HIDDEN_CSS + backgroundCss(image));
  }

  function setPhase(phase) {
    inGame = GAME_PHASES.has(phase);
    showBackground();
  }

  // Home is the LoL tab: no tab is active in a lobby. While Dalia's menu is open
  // over it, the tab only keeps DALIA-UI's mark
  function watchHomeTab() {
    const menu = document.querySelector(".left-nav-menu");
    if (!menu) {
      setTimeout(watchHomeTab, 250);
      return;
    }
    const update = () => {
      const tab = menu.querySelector(".menu_item_navbar_league");
      atHome = !tab || tab.hasAttribute("active") || tab.hasAttribute("daliaLastActive");
      showBackground();
    };
    new MutationObserver(update).observe(menu, {
      attributes: true,
      attributeFilter: ["active", "dalialastactive"],
      childList: true,
      subtree: true,
    });
    update();
  }

  function waitForBridge() {
    const bridge = window.__daliaBridge;
    if (!bridge) {
      setTimeout(waitForBridge, 250);
      return;
    }
    bridge.subscribe("phase-change", (data) => data && data.phase && setPhase(data.phase));
  }

  // Kept loaded, so changing screens never shows an empty background
  const loaded = ["background.gif", "background-blur.gif"].map((file) => {
    const image = new Image();
    image.src = `${FOLDER}/${file}`;
    return image;
  });
  window.__daliaBackgrounds = loaded;

  setPhase("None");
  watchHomeTab();
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];

  // The lobby's banner is inside a component, out of reach of the page's sheet.
  // Invisible rather than removed: it gives the icon and the name their place
  const bannerSheet = new CSSStyleSheet();
  bannerSheet.replaceSync(`.regalia-parties-v2-banner-backdrop {
    visibility: hidden !important;
  }`);
  // The loader's notices ("League is now Unlocked!"): their box is the only one
  // that holds a <style>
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

  // A hidden video still plays, with its sound
  document.addEventListener("playing", ({ target }) => {
    if (target.tagName === "VIDEO" && target.closest("#activity-center, .parties-background")) target.pause();
  }, true);

  // The client's window can be made again in the middle of a game
  fetch("/lol-gameflow/v1/gameflow-phase")
    .then((response) => (response.ok ? response.json() : null))
    .then((phase) => phase && setPhase(phase))
    .catch(() => {});
  waitForBridge();
})();
