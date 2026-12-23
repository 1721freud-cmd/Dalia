(function initRandomSkin() {
  const LOG_PREFIX = "[Dalia-RandomSkin]";
  const REWARDS_SELECTOR = ".skin-selection-item-information.loyalty-reward-icon--rewards";
  const RANDOM_FLAG_ASSET_PATH = "random_flag.png";
  const DICE_DISABLED_ASSET_PATH = "dice-disabled.png";
  const DICE_ENABLED_ASSET_PATH = "dice-enabled.png";

  let bridge = null;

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

  function escapeHtml(str) {
    if (typeof str !== 'string') return String(str);
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  let randomModeActive = false;
  let currentRewardsElement = null;
  let randomFlagImageUrl = null;
  const pendingRandomFlagRequest = new Map();
  let isInChampSelect = false;
  let championLocked = false;

  let diceButtonElement = null;
  let diceButtonState = 'disabled';
  let diceDisabledImageUrl = null;
  let diceEnabledImageUrl = null;
  const pendingDiceImageRequests = new Map();

  const CSS_RULES = `
    .skin-selection-item-information.loyalty-reward-icon--rewards.lu-random-flag-active {
      background-repeat: no-repeat !important;
      background-size: contain !important;
      height: 32px !important;
      width: 32px !important;
      position: absolute !important;
      right: -14px !important;
      top: -14px !important;
      pointer-events: none !important;
      cursor: default !important;
      -webkit-user-select: none !important;
      list-style-type: none !important;
      content: " " !important;
    }
    
    .lu-random-dice-button {
      position: absolute !important;
      width: 38px !important;
      height: 23px !important;
      cursor: pointer !important;
      z-index: 0 !important;
      pointer-events: auto !important;
      background-size: contain !important;
      background-repeat: no-repeat !important;
      background-position: center !important;
      opacity: 1 !important;
      display: block !important;
      visibility: visible !important;
    }
    
    .lu-random-dice-button:hover {
      opacity: 0.8 !important;
    }
  `;

  function log(level, message, data = null) {
    const payload = {
      type: "chroma-log",
      source: "LU-RandomSkin",
      level: level,
      message: message,
      timestamp: Date.now(),
    };
    if (data) payload.data = data;

    if (bridge) bridge.send(payload);

    const consoleMethod = level === "error" ? console.error : level === "warn" ? console.warn : console.log;
    consoleMethod(`${LOG_PREFIX} ${message}`, data || "");
  }

  function handleChampionLocked(data) {
    const wasLocked = championLocked;
    championLocked = data.locked === true;

    log("debug", "Received champion lock state update", { locked: championLocked, wasLocked: wasLocked });

    if (isInChampSelect && championLocked && !wasLocked) {
      log("debug", "Champion locked - creating dice button");
      setTimeout(() => {
        createDiceButton();
        if (randomModeActive) {
          updateRandomFlag();
        }
      }, 100);
    } else if (!championLocked && wasLocked) {
      log("debug", "Champion unlocked - removing dice button");
      if (diceButtonElement) {
        diceButtonElement.remove();
        diceButtonElement = null;
      }
    }
  }

  function handlePhaseChange(data) {
    const wasInChampSelect = isInChampSelect;
    isInChampSelect = data.phase === "ChampSelect" || data.phase === "FINALIZATION";

    if (isInChampSelect && !wasInChampSelect) {
      log("debug", "Entered ChampSelect phase - enabling plugin");
      if (championLocked) {
        setTimeout(() => {
          createDiceButton();
          if (randomModeActive) {
            updateRandomFlag();
          }
        }, 100);
      } else {
        log("debug", "Waiting for champion lock before creating dice button");
      }
    } else if (!isInChampSelect && wasInChampSelect) {
      log("debug", "Left ChampSelect phase - disabling plugin");
      if (currentRewardsElement) {
        hideFlagOnElement(currentRewardsElement);
        currentRewardsElement = null;
      }
      if (diceButtonElement) {
        diceButtonElement.remove();
        diceButtonElement = null;
      }
      if (updateRandomFlag._retryCount) {
        updateRandomFlag._retryCount = 0;
      }
      championLocked = false;
      if (diceButtonElement && diceButtonState === 'enabled') {
        updateDiceButtonImage();
      }
    }
  }

  function handleLocalAssetUrl(data) {
    const assetPath = data.assetPath;
    let url = data.url;

    if (url && typeof url === 'string') {
      url = url.replace('localhost', '127.0.0.1');
    }

    if (assetPath === RANDOM_FLAG_ASSET_PATH && url) {
      randomFlagImageUrl = url;
      pendingRandomFlagRequest.delete(RANDOM_FLAG_ASSET_PATH);
      log("info", "Received random flag image URL from Python", { url: url });

      if (isInChampSelect && randomModeActive) {
        updateRandomFlag();
      }
    } else if (assetPath === DICE_DISABLED_ASSET_PATH && url) {
      diceDisabledImageUrl = url;
      pendingDiceImageRequests.delete(DICE_DISABLED_ASSET_PATH);
      log("info", "Received dice disabled image URL from Python", { url: url });

      if (diceButtonElement && diceButtonState === 'disabled') {
        updateDiceButtonImage();
      }
    } else if (assetPath === DICE_ENABLED_ASSET_PATH && url) {
      diceEnabledImageUrl = url;
      pendingDiceImageRequests.delete(DICE_ENABLED_ASSET_PATH);
      log("info", "Received dice enabled image URL from Python", { url: url });

      if (diceButtonElement && diceButtonState === 'enabled') {
        updateDiceButtonImage();
      }
    }
  }

  function handleRandomModeStateUpdate(data) {
    const wasActive = randomModeActive;
    const previousState = diceButtonState;
    randomModeActive = data.active === true;
    diceButtonState = data.diceState || 'disabled';

    log("info", "Received random mode state update", {
      active: randomModeActive,
      wasActive: wasActive,
      diceState: diceButtonState,
      randomSkinId: data.randomSkinId
    });

    if (!isInChampSelect) {
      return;
    }

    updateDiceButton();

    updateRandomFlag();
  }

  function findRewardsElement() {
    if (!isInChampSelect) {
      return null;
    }

    const allItems = document.querySelectorAll(".skin-selection-item");
    for (const item of allItems) {
      if (item.classList.contains("skin-carousel-offset-2")) {
        const info = item.querySelector(".skin-selection-item-information.loyalty-reward-icon--rewards");
        if (info) {
          return info;
        }
      }
    }

    return null;
  }

  function findDiceButtonContainer() {
    if (!isInChampSelect) {
      return null;
    }

    const carouselContainer = document.querySelector(".skin-selection-carousel-container");
    if (carouselContainer) {
      return carouselContainer;
    }

    const carousel = document.querySelector(".skin-selection-carousel");
    if (carousel) {
      return carousel;
    }

    const mainContainer = document.querySelector(".champion-select-main-container");
    if (mainContainer) {
      const visibleDiv = mainContainer.querySelector("div.visible");
      if (visibleDiv) {
        return visibleDiv;
      }
    }

    return null;
  }

  function findDiceButtonLocation() {
    if (!isInChampSelect) {
      return null;
    }

    const allItems = document.querySelectorAll(".skin-selection-item");
    for (const item of allItems) {
      if (item.classList.contains("skin-carousel-offset-2")) {
        const rect = item.getBoundingClientRect();
        return {
          x: rect.left + rect.width / 2 - 19,
          y: rect.top + 78,
          width: 38,
          height: 23,
          relativeTo: item
        };
      }
    }

    const selectedItem = document.querySelector(".skin-selection-item.skin-selection-item-selected");
    if (selectedItem) {
      const rect = selectedItem.getBoundingClientRect();
      return {
        x: rect.left + rect.width / 2 - 19,
        y: rect.top + 78,
        width: 38,
        height: 23,
        relativeTo: selectedItem
      };
    }

    return null;
  }

  function createDiceButton() {
    if (!championLocked) {
      log("debug", "Cannot create dice button - champion not locked");
      return;
    }

    if (diceButtonElement) {
      diceButtonElement.remove();
      diceButtonElement = null;
    }

    const targetContainer = findDiceButtonContainer();
    if (!targetContainer) {
      if (!createDiceButton._lastLogTime || Date.now() - createDiceButton._lastLogTime > 5000) {
        log("debug", "Could not find dice button container (will retry)");
        createDiceButton._lastLogTime = Date.now();
      }
      return;
    }

    const location = findDiceButtonLocation();
    if (!location) {
      if (!createDiceButton._lastLogTime || Date.now() - createDiceButton._lastLogTime > 5000) {
        log("debug", "Could not find dice button location (will retry)");
        createDiceButton._lastLogTime = Date.now();
      }
      return;
    }

    requestDiceButtonImages();

    const containerRect = targetContainer.getBoundingClientRect();

    const containerComputedStyle = window.getComputedStyle(targetContainer);
    if (containerComputedStyle.position === 'static') {
      targetContainer.style.position = 'relative';
    }

    const button = document.createElement("div");
    button.className = `lu-random-dice-button ${diceButtonState}`;
    button.style.position = "absolute";
    button.style.left = `${location.x - containerRect.left}px`;
    button.style.top = `${location.y - containerRect.top}px`;
    button.style.width = `${location.width}px`;
    button.style.height = `${location.height}px`;
    button.style.zIndex = "0";
    button.style.display = "block";
    button.style.visibility = "visible";
    button.style.opacity = "1";

    targetContainer.appendChild(button);
    diceButtonElement = button;

    updateDiceButtonImage();

    button.addEventListener("click", (e) => {
      e.stopPropagation();
      e.preventDefault();
      handleDiceButtonClick();
    });

    diceButtonElement._relativeTo = location.relativeTo;
    diceButtonElement._container = targetContainer;

    void button.offsetHeight;
    button.style.display = "block";

    log("info", "Created dice button", { x: location.x, y: location.y, state: diceButtonState });
  }

  function updateDiceButtonImage() {
    if (!diceButtonElement) {
      return;
    }

    if (diceButtonState === 'disabled' && diceDisabledImageUrl) {
      diceButtonElement.style.backgroundImage = `url("${diceDisabledImageUrl}")`;
    } else if (diceButtonState === 'enabled' && diceEnabledImageUrl) {
      diceButtonElement.style.backgroundImage = `url("${diceEnabledImageUrl}")`;
    } else {
      requestDiceButtonImages();
    }
  }

  function requestDiceButtonImages() {
    if (!diceDisabledImageUrl && !pendingDiceImageRequests.has(DICE_DISABLED_ASSET_PATH)) {
      pendingDiceImageRequests.set(DICE_DISABLED_ASSET_PATH, true);

      const payload = {
        type: "request-local-asset",
        assetPath: DICE_DISABLED_ASSET_PATH,
        timestamp: Date.now(),
      };

      log("debug", "Requesting dice disabled image from Python", { assetPath: DICE_DISABLED_ASSET_PATH });

      if (bridge) bridge.send(payload);
    }

    if (!diceEnabledImageUrl && !pendingDiceImageRequests.has(DICE_ENABLED_ASSET_PATH)) {
      pendingDiceImageRequests.set(DICE_ENABLED_ASSET_PATH, true);

      const payload = {
        type: "request-local-asset",
        assetPath: DICE_ENABLED_ASSET_PATH,
        timestamp: Date.now(),
      };

      log("debug", "Requesting dice enabled image from Python", { assetPath: DICE_ENABLED_ASSET_PATH });

      if (bridge) bridge.send(payload);
    }
  }

  function updateDiceButton() {
    if (!diceButtonElement) {
      createDiceButton();
      return;
    }

    diceButtonElement.className = `lu-random-dice-button ${diceButtonState}`;

    updateDiceButtonImage();

    log("debug", "Updated dice button state", { state: diceButtonState });
  }

  function handleDiceButtonClick() {
    log("info", "Dice button clicked", { currentState: diceButtonState });

    const payload = {
      type: "dice-button-click",
      state: diceButtonState,
      timestamp: Date.now(),
    };

    if (bridge) {
      bridge.send(payload);
    } else {
      log("warn", "Bridge not ready, dice button click lost");
    }
  }

  function requestRandomFlagImage() {
    if (!randomFlagImageUrl && !pendingRandomFlagRequest.has(RANDOM_FLAG_ASSET_PATH)) {
      pendingRandomFlagRequest.set(RANDOM_FLAG_ASSET_PATH, true);

      const payload = {
        type: "request-local-asset",
        assetPath: RANDOM_FLAG_ASSET_PATH,
        timestamp: Date.now(),
      };

      log("debug", "Requesting random flag image from Python", { assetPath: RANDOM_FLAG_ASSET_PATH });

      if (bridge) bridge.send(payload);
    }
  }

  function updateRandomFlag() {
    if (!isInChampSelect) {
      return;
    }

    const element = findRewardsElement();

    if (!element) {
      if (!isInChampSelect) {
        return;
      }
      log("debug", "Rewards element not found, will retry");
      if (!updateRandomFlag._retryCount) {
        updateRandomFlag._retryCount = 0;
      }
      if (updateRandomFlag._retryCount < 5) {
        updateRandomFlag._retryCount++;
        setTimeout(() => {
          if (isInChampSelect) {
            updateRandomFlag();
          } else {
            updateRandomFlag._retryCount = 0;
          }
        }, 500);
      } else {
        log("warn", "Rewards element not found after 5 retries, giving up");
        updateRandomFlag._retryCount = 0;
      }
      return;
    }

    updateRandomFlag._retryCount = 0;

    if (currentRewardsElement && currentRewardsElement !== element) {
      log("debug", "Selected skin changed - hiding flag on previous element");
      hideFlagOnElement(currentRewardsElement);
    }

    currentRewardsElement = element;

    const computedStyle = window.getComputedStyle(element);
    const isVisible = computedStyle.display !== "none" && computedStyle.visibility !== "hidden" && computedStyle.opacity !== "0";

    if (randomModeActive) {
      if (!randomFlagImageUrl) {
        requestRandomFlagImage();
        return;
      }

      element.style.setProperty("display", "block", "important");
      element.style.setProperty("visibility", "visible", "important");
      element.style.setProperty("opacity", "1", "important");

      element.classList.add("lu-random-flag-active");
      element.style.setProperty("background-image", `url("${randomFlagImageUrl}")`, "important");
      element.style.setProperty("background-repeat", "no-repeat", "important");
      element.style.setProperty("background-size", "contain", "important");
      element.style.setProperty("height", "32px", "important");
      element.style.setProperty("width", "32px", "important");
      element.style.setProperty("position", "absolute", "important");
      element.style.setProperty("right", "-14px", "important");
      element.style.setProperty("top", "-14px", "important");
      element.style.setProperty("pointer-events", "none", "important");
      element.style.setProperty("cursor", "default", "important");
      element.style.setProperty("-webkit-user-select", "none", "important");
      element.style.setProperty("list-style-type", "none", "important");
      element.style.setProperty("content", " ", "important");

      log("info", "Random flag shown on rewards element", {
        url: randomFlagImageUrl,
        display: element.style.display,
        visibility: element.style.visibility
      });
    } else {
      hideFlagOnElement(element);
      log("info", "Random flag hidden on rewards element");
    }
  }

  function hideFlagOnElement(element) {
    if (!element) return;

    element.classList.remove("lu-random-flag-active");

    const hasHistoricFlag = element.classList.contains("lu-historic-flag-active");

    if (!hasHistoricFlag) {
      element.style.removeProperty("background-image");
      element.style.removeProperty("background-repeat");
      element.style.removeProperty("background-size");
      element.style.removeProperty("height");
      element.style.removeProperty("width");
      element.style.removeProperty("position");
      element.style.removeProperty("right");
      element.style.removeProperty("top");
      element.style.removeProperty("pointer-events");
      element.style.removeProperty("cursor");
      element.style.removeProperty("-webkit-user-select");
      element.style.removeProperty("list-style-type");
      element.style.removeProperty("content");
      element.style.setProperty("display", "none", "important");
      element.style.setProperty("visibility", "hidden", "important");
      element.style.setProperty("opacity", "0", "important");
    } else {
      const bgImage = element.style.getPropertyValue("background-image");
      if (bgImage && bgImage.includes("random_flag.png")) {
        element.style.removeProperty("background-image");
      }
    }
  }

  async function init() {
    log("info", "Initializing LU-RandomSkin plugin");

    bridge = await waitForBridge();

    randomModeActive = false;
    diceButtonState = 'disabled';

    const style = document.createElement("style");
    style.textContent = CSS_RULES;
    document.head.appendChild(style);

    bridge.subscribe("random-mode-state", handleRandomModeStateUpdate);
    bridge.subscribe("local-asset-url", handleLocalAssetUrl);
    bridge.subscribe("phase-change", handlePhaseChange);
    bridge.subscribe("champion-locked", handleChampionLocked);

    bridge.onReady(() => {
      requestRandomFlagImage();
      requestDiceButtonImages();
    });

    const observer = new MutationObserver(() => {
      if (!isInChampSelect) {
        return;
      }

      if (randomModeActive && !currentRewardsElement) {
        updateRandomFlag();
      }
      if (!diceButtonElement && championLocked) {
        createDiceButton();
      }
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true,
    });

    log("info", "LU-RandomSkin plugin initialized");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

