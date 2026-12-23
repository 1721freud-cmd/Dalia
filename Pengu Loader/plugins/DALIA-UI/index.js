(function enableLockedSkinPreview() {
  const LOG_PREFIX = "[Dalia-UI][skin-preview]";
  const INLINE_ID = "lpp-ui-unlock-skins-css-inline";
  const BORDER_CLASS = "lpp-skin-border";
  const HIDDEN_CLASS = "lpp-skin-hidden";
  const CHROMA_CONTAINER_CLASS = "lpp-chroma-container";
  const VISIBLE_OFFSETS = new Set([0, 1, 2, 3, 4]);

  const LOADER_LABEL = "Rose";

  function brandLoader(shadowRoot) {
    shadowRoot.querySelectorAll("a[href]").forEach((link) => {
      if (/discord\.gg|ko-fi\.com|github\.com/.test(link.getAttribute("href"))) {
        link.style.display = "none";
      }
    });
    const walker = document.createTreeWalker(shadowRoot, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeValue.trim() === LOADER_LABEL) node.nodeValue = "Dalia";
    }
  }

  function setupLoaderBranding() {
    let attachedHost = null;
    let shadowObserver = null;

    const attach = () => {
      const host = document.getElementById("pengu-root");
      const shadowRoot = host && host.shadowRoot;
      if (!shadowRoot) return false;

      if (attachedHost === host) {
        brandLoader(shadowRoot);
        return true;
      }

      if (shadowObserver) shadowObserver.disconnect();
      attachedHost = host;
      brandLoader(shadowRoot);
      shadowObserver = new MutationObserver(() => {
        brandLoader(shadowRoot);
      });
      shadowObserver.observe(shadowRoot, {
        characterData: true,
        childList: true,
        subtree: true,
      });
      return true;
    };

    if (attach()) return;

    const documentObserver = new MutationObserver(() => {
      if (attach()) documentObserver.disconnect();
    });
    documentObserver.observe(document.documentElement, {
      childList: true,
      subtree: true,
    });
    setTimeout(() => documentObserver.disconnect(), 30000);
  }

  function waitForBridge() {
    return new Promise((resolve, reject) => {
      const timeout = 10000;
      const interval = 50;
      let elapsed = 0;
      const check = () => {
        if (window.__daliaBridge) return resolve(window.__daliaBridge);
        elapsed += interval;
        if (elapsed >= timeout) return reject(new Error("Bridge not available"));
        setTimeout(check, interval);
      };
      check();
    });
  }

  let lastBaseSkinSkipRequest = 0;
  const BASE_SKIN_SKIP_REQUEST_TIME_WINDOW_MS = 5000;

  function handleSkipBaseSkin(payload) {
    lastBaseSkinSkipRequest = Date.now();
    log.info("received base skin skip request from dalia");
  }

  function interceptChampSelectWebsocket() {
    window.rcp.postInit("rcp-fe-lol-champ-select", (api) => {
      try {
        const ws = api.champSelectBinding.socket._websocket;
        const parentOnMessage = ws.onmessage;

        ws.onmessage = function (event) {
          try {
            const payload = JSON.parse(event.data);
            if (payload[1] == "OnJsonApiEvent") {
              const eventData = payload[2];
              if (eventData["uri"] == "/lol-champ-select/v1/skin-selector-info") {
                if (eventData["data"]?.["selectedSkinId"] != 0) {
                  if (Date.now() - lastBaseSkinSkipRequest < BASE_SKIN_SKIP_REQUEST_TIME_WINDOW_MS) {
                    log.info("skipping base skin");
                    return;
                  } else {
                    log.info("not skipping base skin: no request received from dalia (in time)");
                  }
                }
              }
            }

            return parentOnMessage.call(this, event);
          } catch(e) {
            log.error("Error during WebSocket response parse: ", e);
          }
        };
        log.info("Websocket Interception successful");
      } catch (e) {
        log.error("Failed WebSocket interception: ", e);
      }
    });
  }

  const INLINE_RULES = `
    lol-uikit-navigation-item.menu_item_Golden\\ Dalia {
      position: relative;
    }

    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section.active::before,
    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section.active::after,
    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section.active,
    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section.active .section-glow,
    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section.active .section-glow-container {
      display: none !important;
      background: none !important;
      background-image: none !important;
    }

    lol-uikit-navigation-item.menu_item_Golden\\ Dalia .section:hover::after {
      opacity: 0 !important;
      background: none !important;
      background-image: none !important;
    }

    .skin-selection-carousel .skin-selection-item {
      position: relative;
      z-index: 1;
    }

    .skin-selection-carousel .skin-selection-item .skin-selection-item-information {
      position: relative;
      z-index: 2;
    }

    .skin-selection-carousel .skin-selection-item.disabled,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] {
      filter: grayscale(0) saturate(1.1) contrast(1.05) !important;
      -webkit-filter: grayscale(0) saturate(1.1) contrast(1.05) !important;
      pointer-events: auto !important;
      cursor: pointer !important;
    }

    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail {
      filter: grayscale(0) saturate(1.15) contrast(1.05) !important;
      -webkit-filter: grayscale(0) saturate(1.15) contrast(1.05) !important;
      transition: filter 0.25s ease;
    }

    .skin-selection-carousel .skin-selection-item:not(.disabled):not([aria-disabled="true"]):not(.skin-selection-item-selected):hover .skin-selection-thumbnail {
      filter: brightness(1.2) saturate(1.1) !important;
      -webkit-filter: brightness(1.2) saturate(1.1) !important;
      transition: filter 0.25s ease;
    }

    .skin-selection-carousel .skin-selection-item.disabled:not(.skin-selection-item-selected):hover .skin-selection-thumbnail,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]:not(.skin-selection-item-selected):hover .skin-selection-thumbnail {
      filter: brightness(1.2) saturate(1.1) !important;
      -webkit-filter: brightness(1.2) saturate(1.1) !important;
      transition: filter 0.25s ease;
    }

    .skin-selection-carousel .skin-selection-item.disabled::before,
    .skin-selection-carousel .skin-selection-item.disabled::after,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]::before,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"]::after,
    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail::before,
    .skin-selection-carousel .skin-selection-item.disabled .skin-selection-thumbnail::after,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail::before,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .skin-selection-thumbnail::after {
      display: none !important;
    }

    .skin-selection-carousel .skin-selection-item.disabled .locked-state,
    .skin-selection-carousel .skin-selection-item[aria-disabled="true"] .locked-state {
      display: none !important;
    }

    .skin-selection-carousel .skin-selection-item.${HIDDEN_CLASS} {
      pointer-events: none !important;
    }

    .champion-select .hidden .skin-select,
    .champion-select .hidden .skin-select *,
    .champion-select .hidden .skin-select .skin-selection-carousel .skin-selection-item,
    .champion-select .hidden .skin-select .skin-selection-carousel .skin-selection-item * {
      pointer-events: none !important;
    }

    .champion-select .uikit-background-switcher.locked:after {
      background: none !important;
    }

    .unlock-skin-hit-area {
      display: none !important;
      pointer-events: none !important;
    }

    .unlock-skin-hit-area .locked-state {
      display: none !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item .skin-selection-thumbnail {
      height: 100% !important;
      margin: 0 !important;
      transition: filter 0.25s ease !important;
      transform: none !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item.skin-selection-item-selected {
      background: #3c3c41 !important;
    }

    .skin-selection-carousel-container .skin-selection-carousel .skin-selection-item.skin-selection-item-selected .skin-selection-thumbnail {
      height: 100% !important;
      margin: 0 !important;
    }

    .skin-selection-carousel .skin-selection-item .lpp-skin-border {
      position: absolute;
      inset: -2px;
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #4f4f54 0%, #3c3c41 50%, #29272b 100%);
      border-image-slice: 1;
      border-radius: inherit;
      box-sizing: border-box;
      pointer-events: none;
      z-index: 0;
    }

    .skin-selection-carousel .skin-selection-item.skin-carousel-offset-2 .lpp-skin-border {
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #c8aa6e 0%, #c89b3c 44%, #a07b32 59%, #785a28 100%);
      border-image-slice: 1;
      box-shadow: inset 0 0 0 1px rgba(1, 10, 19, 0.6);
    }

    .skin-selection-carousel .skin-selection-item:not(.skin-selection-item-selected):hover .lpp-skin-border {
      border: 2px solid transparent;
      border-image-source: linear-gradient(0deg, #c8aa6e 0%, #c89b3c 44%, #a07b32 59%, #785a28 100%);
      border-image-slice: 1;
      box-shadow: inset 0 0 0 1px rgba(1, 10, 19, 0.6);
    }

    .skin-selection-carousel .skin-selection-item .${CHROMA_CONTAINER_CLASS} {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: flex-end;
      justify-content: center;
      pointer-events: none;
      z-index: 4;
      overflow: hidden;
    }

    .skin-selection-carousel .skin-selection-item .${CHROMA_CONTAINER_CLASS} .chroma-button {
      display: none !important;
      pointer-events: none !important;
    }
    .shared-skin-chroma-modal {
      display: none !important;
      pointer-events: none !important;
    }
    .chroma-button.chroma-selection {
      display: none !important;
    }

    .thumbnail-wrapper {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }

    .skin-thumbnail-img {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }

    .locked-state {
      display: none !important;
    }

    .unlock-skin-hit-area {
      display: none !important;
      pointer-events: none !important;
    }

    .skin-selection-carousel-container {
      clip-path: inset(-200px -9999px -9999px -9999px) !important;
    }

    .skins-pane .skins-pane__locked-overlay,
    .skins-pane .skins-pane__locked-icon {
      display: none !important;
    }

    .skins-pane .skins-pane__skin-card,
    .skins-pane .skins-pane__skin-image {
      filter: grayscale(0) saturate(1) contrast(1) !important;
      -webkit-filter: grayscale(0) saturate(1) contrast(1) !important;
    }
  `;

  const log = {
    info: (msg, extra) => console.info(`${LOG_PREFIX} ${msg}`, extra ?? ""),
    warn: (msg, extra) => console.warn(`${LOG_PREFIX} ${msg}`, extra ?? ""),
    error: (msg, extra) => console.error(`${LOG_PREFIX} ${msg}`, extra ?? ""),
  };

  function injectInlineRules() {
    if (document.getElementById(INLINE_ID)) {
      return;
    }

    const styleTag = document.createElement("style");
    styleTag.id = INLINE_ID;
    styleTag.textContent = INLINE_RULES;
    document.head.appendChild(styleTag);
    log.info("inline styles applied");
  }

  function ensureBorderFrame(skinItem) {
    if (!skinItem) {
      return;
    }

    let border = skinItem.querySelector(`.${BORDER_CLASS}`);
    if (!border) {
      border = document.createElement("div");
      border.className = BORDER_CLASS;
      border.setAttribute("aria-hidden", "true");
    }

    const chromaContainer = skinItem.querySelector(
      `.${CHROMA_CONTAINER_CLASS}`
    );
    if (chromaContainer && border.nextSibling !== chromaContainer) {
      skinItem.insertBefore(border, chromaContainer);
      return;
    }

    if (border.parentElement !== skinItem || border !== skinItem.firstChild) {
      skinItem.insertBefore(border, skinItem.firstChild || null);
    }
  }

  function ensureChromaContainer(skinItem) {
    if (!skinItem) {
      return;
    }

    const chromaButton = skinItem.querySelector(".outer-mask .chroma-button");
    if (!chromaButton) {
      return;
    }

    let container = skinItem.querySelector(`.${CHROMA_CONTAINER_CLASS}`);
    if (!container) {
      container = document.createElement("div");
      container.className = CHROMA_CONTAINER_CLASS;
      container.setAttribute("aria-hidden", "true");
      skinItem.appendChild(container);
    } else if (container.parentElement !== skinItem) {
      skinItem.appendChild(container);
    }

    if (
      container.previousSibling &&
      !container.previousSibling.classList?.contains(BORDER_CLASS)
    ) {
      const border = skinItem.querySelector(`.${BORDER_CLASS}`);
      if (border) {
        skinItem.insertBefore(border, container);
      }
    }

    if (chromaButton.parentElement !== container) {
      container.appendChild(chromaButton);
    }
  }

  function parseCarouselOffset(skinItem) {
    const offsetClass = Array.from(skinItem.classList).find((cls) =>
      cls.startsWith("skin-carousel-offset")
    );
    if (!offsetClass) {
      return null;
    }

    const match = offsetClass.match(/skin-carousel-offset-(-?\d+)/);
    if (!match) {
      return null;
    }

    const value = Number.parseInt(match[1], 10);
    return Number.isNaN(value) ? null : value;
  }

  function isOffsetVisible(offset) {
    if (offset === null) {
      return true;
    }

    return VISIBLE_OFFSETS.has(offset);
  }

  function applyOffsetVisibility(skinItem) {
    if (!skinItem) {
      return;
    }

    const offset = parseCarouselOffset(skinItem);
    const shouldBeVisible = isOffsetVisible(offset);

    skinItem.classList.toggle("lpp-visible-skin", shouldBeVisible);
    skinItem.classList.toggle(HIDDEN_CLASS, !shouldBeVisible);

    if (shouldBeVisible) {
      skinItem.style.removeProperty("pointer-events");
    } else {
      skinItem.style.setProperty("pointer-events", "none", "important");
    }
  }

  function markSkinsAsOwned() {
    document
      .querySelectorAll(".thumbnail-wrapper.unowned")
      .forEach((wrapper) => {
        wrapper.classList.remove("unowned");
        wrapper.classList.add("owned");
      });

    document.querySelectorAll(".purchase-available").forEach((element) => {
      element.classList.remove("purchase-available");
      element.classList.add("active");
    });

    document.querySelectorAll(".purchase-disabled").forEach((element) => {
      element.classList.remove("purchase-disabled");
    });
  }

  const swiftplayBanners = new Map();

  function champFolder(src) {
    const match = /\/Characters\/([^/]+)\//i.exec(src || "");
    return match ? match[1].toLowerCase() : null;
  }

  function pickedSplash(wrapper) {
    const thumb = wrapper.querySelector(".skin-thumbnail-img");
    const match = thumb && /url\(["']?([^"')]+)["']?\)/.exec(thumb.style.backgroundImage);
    return match ? match[1].replace("_splash_tile_", "_splash_centered_") : null;
  }

  function clientSplash(img) {
    const src = img.getAttribute("src");
    return img.dataset.daliaBanner && src === img.dataset.daliaBanner ? img.dataset.daliaOriginal : src;
  }

  function syncSwiftplayBanners() {
    const active = document.querySelector(".quick-play-skin-select-component .thumbnail-wrapper.active-skin");
    const tile = document.querySelector(".quick-play-loadout-selection-hitbox.selected .champion-slot-tile");
    if (active && tile) {
      const original = clientSplash(tile);
      const picked = pickedSplash(active);
      if (original && picked && champFolder(original) === champFolder(picked)) {
        if (picked === original) {
          swiftplayBanners.delete(original);
        } else {
          swiftplayBanners.set(original, picked);
        }
      }
    }

    document.querySelectorAll('img[src*="_splash_centered_"]').forEach((img) => {
      const src = img.getAttribute("src");
      if (src !== img.dataset.daliaBanner) {
        img.dataset.daliaOriginal = src;
      }
      const picked = swiftplayBanners.get(img.dataset.daliaOriginal);
      if (picked && src !== picked) {
        img.dataset.daliaBanner = picked;
        img.setAttribute("src", picked);
      } else if (!picked && img.dataset.daliaBanner && src === img.dataset.daliaBanner) {
        img.setAttribute("src", img.dataset.daliaOriginal);
      }
    });
  }

  function removeAgeRatingInChampSelect() {
    if (!document.querySelector(".champion-select") && !document.querySelector(".skin-selection-carousel")) {
      return;
    }
    document.querySelectorAll(".vng-age-rating").forEach((el) => el.remove());
    document.querySelectorAll(".vng-age-rating-container").forEach((el) => el.remove());
  }

  const CLASSIC_ENABLED_LABELS = {
    pt: "Habilitada",
    es: "Habilitada",
    en: "Enabled",
    fr: "Activée",
    de: "Aktiviert",
    it: "Abilitata",
    pl: "Włączona",
    ro: "Activată",
    tr: "Etkin",
    ru: "Доступен",
  };
  let classicEnabledLabel = CLASSIC_ENABLED_LABELS.en;

  function loadClassicEnabledLabel() {
    fetch("/riotclient/region-locale")
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        const language = String((data && data.locale) || "")
          .slice(0, 2)
          .toLowerCase();
        classicEnabledLabel = CLASSIC_ENABLED_LABELS[language] || CLASSIC_ENABLED_LABELS.en;
      })
      .catch((error) => log.warn("could not read client locale for Rift Classic labels", error));
  }

  function relabelClassicLockedSkin() {
    const subtitle = document.querySelector(".skins-pane .skins-pane__sub-title");
    if (!subtitle) return;
    const centerLocked = document.querySelector(".skins-pane .skins-pane__skin-card--center-tile .skins-pane__locked-overlay");
    if (centerLocked && subtitle.textContent.trim() !== classicEnabledLabel) {
      subtitle.textContent = classicEnabledLabel;
    }
  }

  function scanSkinSelection() {
    injectInlineRules();

    document.querySelectorAll(".skin-selection-item").forEach((skinItem) => {
      ensureChromaContainer(skinItem);
      ensureBorderFrame(skinItem);
      applyOffsetVisibility(skinItem);
    });

    relabelClassicLockedSkin();

    markSkinsAsOwned();
    syncSwiftplayBanners();

    removeAgeRatingInChampSelect();
  }

  const SCAN_GAP_MS = 50;

  function spaced(scan) {
    let timer = null;
    let last = -Infinity;
    const run = () => {
      timer = null;
      last = Date.now();
      scan();
    };
    const request = () => {
      if (timer !== null) return;
      const wait = last + SCAN_GAP_MS - Date.now();
      if (wait <= 0) run();
      else timer = setTimeout(run, wait);
    };
    request.cancel = () => {
      clearTimeout(timer);
      timer = null;
    };
    return request;
  }

  function setupSkinObserver() {
    const requestScan = spaced(scanSkinSelection);
    const observer = new MutationObserver(requestScan);
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class"],
    });

    const intervalId = setInterval(scanSkinSelection, 500);

    const handleResize = () => {
      scanSkinSelection();
    };
    window.addEventListener("resize", handleResize, { passive: true });

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        scanSkinSelection();
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange, false);

    return () => {
      observer.disconnect();
      requestScan.cancel();
      clearInterval(intervalId);
      window.removeEventListener("resize", handleResize);
      document.removeEventListener("visibilitychange", handleVisibilityChange, false);
    };
  }

  let skinObserverCleanup = null;

  function startSkinObserverGated() {
    if (skinObserverCleanup) return;
    skinObserverCleanup = setupSkinObserver();
  }

  function stopSkinObserverGated() {
    if (!skinObserverCleanup) return;
    try {
      skinObserverCleanup();
    } catch (e) {
      log.warn("Skin observer cleanup failed", String(e));
    }
    skinObserverCleanup = null;
  }

  function handlePhaseChangeFromPython(data) {
    const phase = data && data.phase;
    if (!phase) return;
    if (phase === "InProgress") {
      stopSkinObserverGated();
    } else {
      startSkinObserverGated();
    }
  }

  function attachGoldenDaliaListeners(navItem) {
    if (navItem.dataset.lppDiscordAttached === "true") {
      return;
    }

    navItem.addEventListener(
      "click",
      (e) => {
        const lastActiveNavItem = document.querySelector(".main-nav-bar > * > lol-uikit-navigation-item[active]");
        if (lastActiveNavItem && lastActiveNavItem !== navItem) {
          lastActiveNavItem.setAttribute("daliaLastActive", true);
        }

        const event = new CustomEvent("dalia-open-settings", {
          detail: { navItem: navItem },
          bubbles: true,
          cancelable: true,
        });
        window.dispatchEvent(event);
        log.info("Dispatched dalia-open-settings event from Golden Dalia button");
      },
      true
    );

    const setupSectionHandlers = () => {
      const section = navItem.querySelector(".section");
      if (section && !section.dataset.lppDiscordHandler) {
        section.dataset.lppDiscordHandler = "true";

        section.addEventListener(
          "click",
          (e) => {
            e.stopPropagation();
            e.preventDefault();

            const event = new CustomEvent("dalia-open-settings", {
              detail: { navItem: navItem },
              bubbles: true,
              cancelable: true,
            });
            window.dispatchEvent(event);
            log.info(
              "Dispatched dalia-open-settings event from Golden Dalia section"
            );

            section.classList.remove("active");
          },
          true
        );

        const activeObserver = new MutationObserver((mutations) => {
          mutations.forEach((mutation) => {
            if (
              mutation.type === "attributes" &&
              mutation.attributeName === "class"
            ) {
              if (section.classList.contains("active")) {
                section.classList.remove("active");
              }
            }
          });
        });

        activeObserver.observe(section, {
          attributes: true,
          attributeFilter: ["class"],
        });

        navItem.dataset.lppActiveObserver = "true";
        return true;
      }
      return false;
    };

    if (!setupSectionHandlers()) {
      const sectionObserver = new MutationObserver(() => {
        if (setupSectionHandlers()) {
          sectionObserver.disconnect();
        }
      });

      sectionObserver.observe(navItem, {
        childList: true,
        subtree: true,
      });

      setTimeout(() => {
        setupSectionHandlers();
        sectionObserver.disconnect();
      }, 500);
    }

    navItem.dataset.lppDiscordAttached = "true";
  }

  function injectGoldenDaliaNavItem() {
    const leftNavMenu = document.querySelector(".left-nav-menu");
    if (!leftNavMenu) {
      return false;
    }

    const existingItem = leftNavMenu.querySelector(".menu_item_Golden.Dalia");
    if (existingItem) {
      attachGoldenDaliaListeners(existingItem);
      return true;
    }

    const navItem = document.createElement("lol-uikit-navigation-item");
    navItem.id = `ember${Date.now()}`;
    navItem.className =
      "main-navigation-menu-item menu_item_Golden Dalia ember-view";
    navItem.textContent = "Dalia";
    leftNavMenu.appendChild(navItem);

    attachGoldenDaliaListeners(navItem);

    log.info("Golden Dalia navigation item injected");
    return true;
  }

  function setupNavObserver() {
    if (injectGoldenDaliaNavItem()) {
      return;
    }

    const observer = new MutationObserver(() => {
      if (injectGoldenDaliaNavItem()) {
        observer.disconnect();
      }
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
    });

    const intervalId = setInterval(() => {
      if (injectGoldenDaliaNavItem()) {
        clearInterval(intervalId);
        observer.disconnect();
      }
    }, 500);

    setTimeout(() => {
      observer.disconnect();
      clearInterval(intervalId);
    }, 30000);
  }

  let _initializing = false;
  let _initialized = false;
  let _retryCount = 0;
  const MAX_RETRIES = 100;

  async function init() {
    if (_initialized) {
      return;
    }
    if (_initializing) {
      if (!document || !document.head) {
        if (_retryCount >= MAX_RETRIES) {
          log.error(
            `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`
          );
          _initializing = false;
          _retryCount = 0;
          return;
        }
        _retryCount++;
        requestAnimationFrame(() => {
          init().catch((err) => {
            log.error("Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
    } else {
      _initializing = true;

      if (!document || !document.head) {
        if (_retryCount >= MAX_RETRIES) {
          log.error(
            `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`
          );
          _initializing = false;
          _retryCount = 0;
          return;
        }
        _retryCount++;
        requestAnimationFrame(() => {
          init().catch((err) => {
            log.error("Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
    }
    
    try {
      const bridge = await waitForBridge();

      bridge.subscribe("skip-base-skin", handleSkipBaseSkin);
      bridge.subscribe("phase-change", handlePhaseChangeFromPython);
      setupLoaderBranding();

      interceptChampSelectWebsocket();
      loadClassicEnabledLabel();
      injectInlineRules();
      scanSkinSelection();
      startSkinObserverGated();
      setupNavObserver();
      log.info("skin preview overrides active");
      _initialized = true;
      _retryCount = 0;
    } catch (err) {
      log.error("Init failed:", err);
      throw err;
    } finally {
      _initializing = false;
    }
  }

  if (typeof document === "undefined") {
    log.warn("document unavailable; aborting");
    return;
  }

  if (document.readyState === "loading") {
    document.addEventListener(
      "DOMContentLoaded",
      () => {
        init().catch((err) => {
          log.error("Init failed:", err);
        });
      },
      { once: true }
    );
  } else {
    init().catch((err) => {
      log.error("Init failed:", err);
    });
  }
})();
