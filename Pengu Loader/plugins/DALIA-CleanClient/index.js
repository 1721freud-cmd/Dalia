(function cleanClient() {
  const FOLDER = "https://plugins/DALIA-CleanClient";

  const HIDDEN_CSS = `#activity-center,
  div[id^="index_loading_div"],
  .parties-view .parties-background,
  .v2-banner-placeholder .placeholder-invited-container,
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

  function showBackground(image) {
    if (image === shown) return;
    shown = image;
    sheet.replaceSync(HIDDEN_CSS + backgroundCss(image));
  }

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

  new Image().src = `${FOLDER}/background-blur.jpg`;
  showBackground("background.jpg");
  watchHomeTab();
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
})();
