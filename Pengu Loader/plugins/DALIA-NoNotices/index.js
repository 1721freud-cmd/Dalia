(function noNotices() {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`.lol-uikit-contextual-notification-targeted-layer:has(.parties-first-experience-tooltip),
  lol-uikit-flyout-frame:has(.parties-first-experience-tooltip) {
    display: none !important;
  }`);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
})();
