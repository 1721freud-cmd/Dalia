/**
 * @name DALIA-CleanClient
 * @description A clean client from the moment it opens: the home screen without
 * its news, offers and video, the top bar without the TFT and Classic tabs, and
 * one background behind every screen, blurred on all but the home screen.
 * The loading screen, with the loader's picture and name, is not shown.
 * The lobby has no Progress / Invited panel, and its players no banner behind
 * their icon and name, nor empty places for challenge tokens. The player's
 * own positions are only shown where they are chosen, next to Find Match. An empty friends list says nothing.
 * All of it is only hidden: the client keeps working as usual underneath.
 */
(function cleanClient() {
  const FOLDER = "https://plugins/DALIA-CleanClient";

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

  // The blurred image is a file made beforehand: a CSS blur would be worked out
  // again each time the client draws
  function showBackground(image) {
    if (image === shown) return;
    shown = image;
    sheet.replaceSync(HIDDEN_CSS + backgroundCss(image));
  }

  // Home is the LoL tab: no tab is active in a lobby, and Dalia's is while its
  // menu is open
  function watchHomeTab() {
    const menu = document.querySelector(".left-nav-menu");
    if (!menu) {
      setTimeout(watchHomeTab, 250);
      return;
    }
    const update = () => {
      const tab = menu.querySelector(".menu_item_navbar_league");
      showBackground(!tab || tab.hasAttribute("active") ? "background.jpg" : "background-blur.jpg");
    };
    new MutationObserver(update).observe(menu, {
      attributes: true,
      attributeFilter: ["active"],
      childList: true,
      subtree: true,
    });
    update();
  }

  // Loaded now, so the first change of screen does not show an empty background
  new Image().src = `${FOLDER}/background-blur.jpg`;
  showBackground("background.jpg");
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
})();
