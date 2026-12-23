/**
 * @name DALIA-NoNotices
 * @description Hides the "Your party is open" notice. The client keeps a mark
 * that it was seen, but shows it again when a party opens before it has read it.
 */
(function noNotices() {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`.lol-uikit-contextual-notification-targeted-layer:has(.parties-first-experience-tooltip),
  lol-uikit-flyout-frame:has(.parties-first-experience-tooltip) {
    display: none !important;
  }`);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
})();
