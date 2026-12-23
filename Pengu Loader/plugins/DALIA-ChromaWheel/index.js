(function createFakeChromaButton() {
  const LOG_PREFIX = "[LU-ChromaButton]";
  console.log(`${LOG_PREFIX} JS Loaded`);
  const BUTTON_CLASS = "lu-chroma-button";
  const BUTTON_SELECTOR = `.${BUTTON_CLASS}`;
  const PANEL_CLASS = "lu-chroma-panel";
  const PANEL_ID = "lu-chroma-panel-container";
  const SKIN_SELECTORS = [
    ".skin-name-text",
    ".skin-name",
  ];
  const SPECIAL_BASE_SKIN_IDS = new Set([99007]);
  const SPECIAL_CHROMA_SKIN_IDS = new Set([100001, 88888]);
  const HOL_SKIN_IDS = new Set([145070, 145071, 103085, 103086, 103087]);
  const chromaParentMap = new Map();
  let skinMonitorState = null;
  const championSkinCache = new Map();
  const skinChromaCache = new Map();
  const skinToChampionMap = new Map();
  const pendingChampionRequests = new Map();

  let selectedChromaData = null;
  let pythonChromaState = null;
  let championLocked = false;
  let currentPhase = null;

  function escapeHtml(str) {
    if (typeof str !== 'string') return String(str);
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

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

  const CHROMA_CLICK_SOUND_URL =
    "https://127.0.0.1:65236/fe/lol-champ-select/sounds/sfx-cs-button-chromas-click.ogg";

  let chromaClickAudio = null;
  function playChromaClickSound() {
    try {
      if (!chromaClickAudio) {
        chromaClickAudio = new Audio(CHROMA_CLICK_SOUND_URL);
      } else {
        chromaClickAudio.currentTime = 0;
      }
      chromaClickAudio.play().catch((err) => {
        if (window?.console) {
          console.debug(
            "[ChromaWheel] Failed to play chroma click sound:",
            err
          );
        }
      });
    } catch (err) {
      if (window?.console) {
        console.debug(
          "[ChromaWheel] Error initializing chroma click sound:",
          err
        );
      }
    }
  }

  const CSS_RULES = `
    .${BUTTON_CLASS} {
      pointer-events: auto;
      -webkit-user-select: none;
      list-style-type: none;
      cursor: pointer;
      display: block !important;
      bottom: 1px;
      height: 25px;
      left: 50%;
      position: absolute;
      transform: translateX(-50%) translateY(50%);
      width: 25px;
      z-index: 10;
      direction: ltr;
    }

    .skin-selection-item .${BUTTON_CLASS} {
      left: 50%;
    }

    .${BUTTON_CLASS}[data-hidden],
    .${BUTTON_CLASS}[data-hidden] * {
      pointer-events: none !important;
      cursor: default !important;
      visibility: hidden !important;
    }

    .${BUTTON_CLASS} .outer-mask {
      pointer-events: auto;
      -webkit-user-select: none;
      list-style-type: none;
      cursor: pointer;
      border-radius: 50%;
      box-shadow: 0 0 4px 1px rgba(1,10,19,.25);
      box-sizing: border-box;
      height: 100%;
      overflow: hidden;
      position: relative;
    }

    .${BUTTON_CLASS} .frame-color {
      --champion-preview-hover-animation-percentage: 0%;
      --column-height: 95px;
      --font-display: "LoL Display","Times New Roman",Times,Baskerville,Georgia,serif;
      --font-body: "LoL Body",Arial,"Helvetica Neue",Helvetica,sans-serif;
      pointer-events: auto;
      -webkit-user-select: none;
      list-style-type: none;
      cursor: default;
      background-image: linear-gradient(0deg,#695625 0,#a9852d 23%,#b88d35 93%,#c8aa6e);
      box-sizing: border-box;
      height: 100%;
      overflow: hidden;
      width: 100%;
      padding: 2px;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .${BUTTON_CLASS} .content {
      pointer-events: auto;
      -webkit-user-select: none;
      list-style-type: none;
      cursor: pointer;
      display: block;
      background: url(/fe/lol-champ-select/images/config/button-chroma.png) no-repeat;
      background-size: contain;
      border: 2px solid #010a13;
      border-radius: 50%;
      box-sizing: border-box;
      height: 20px;
      width: 20px;
      margin: 0;
      flex-shrink: 0;
    }

    .${BUTTON_CLASS} .inner-mask {
      -webkit-user-select: none;
      list-style-type: none;
      cursor: default;
      border-radius: 50%;
      box-sizing: border-box;
      overflow: hidden;
      pointer-events: none;
      position: absolute;
      box-shadow: inset 0 0 4px 4px rgba(0,0,0,.75);
      width: calc(100% - 4px);
      height: calc(100% - 4px);
      left: 2px;
      top: 2px;
    }

    .thumbnail-wrapper.active-skin,
    .skin-selection-item {
      position: relative;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} {
      direction: ltr;
      background: transparent;
      cursor: pointer;
      height: 28px;
      width: 28px;
      bottom: 1px;
      left: 50%;
      position: absolute;
      transform: translateX(-50%) translateY(50%);
      z-index: 10;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} .outer-mask {
      display: block;
    }

    .chroma.icon {
      display: none !important;
    }

    .${PANEL_CLASS} {
      position: fixed;
      z-index: 10000;
      pointer-events: all;
      -webkit-user-select: none;
    }

    .${PANEL_CLASS}[data-no-button] {
      pointer-events: none;
      cursor: default !important;
    }

    .${PANEL_CLASS}[data-no-button] * {
      pointer-events: none !important;
      cursor: default !important;
    }

    .${PANEL_CLASS} .chroma-modal {
      background: #000;
      display: flex;
      flex-direction: column;
      width: 305px;
      position: relative;
      z-index: 0;
    }
    
    .${PANEL_CLASS} .chroma-modal.chroma-view {
      max-height: 420px;
      min-height: 355px;
    }
    
    .${PANEL_CLASS} .flyout {
      position: absolute;
      overflow: visible;
      pointer-events: all;
      -webkit-user-select: none;
    }

    .${PANEL_CLASS}[data-no-button] .flyout {
      pointer-events: none !important;
      cursor: default !important;
    }
    
    .${PANEL_CLASS} .flyout-frame {
      position: relative;
      transition: 250ms all cubic-bezier(0.02, 0.85, 0.08, 0.99);
    }
    
    .${PANEL_CLASS} .flyout .caret,
    .${PANEL_CLASS} .flyout [class*="caret"],
    .${PANEL_CLASS} lol-uikit-flyout-frame .caret,
    .${PANEL_CLASS} lol-uikit-flyout-frame [class*="caret"],
    .${PANEL_CLASS} .flyout::part(caret),
    .${PANEL_CLASS} lol-uikit-flyout-frame::part(caret) {
      z-index: 3 !important;
      position: relative;
    }
    
    .${PANEL_CLASS} .border {
      position: absolute;
      top: 0;
      left: 0;
      box-sizing: border-box;
      background-color: transparent;
      box-shadow: 0 0 0 1px rgba(1,10,19,0.48);
      transition: 250ms all cubic-bezier(0.02, 0.85, 0.08, 0.99);
      border-top: 2px solid transparent;
      border-left: 2px solid transparent;
      border-right: 2px solid transparent;
      border-bottom: none;
      border-image: linear-gradient(to top, #785a28 0, #463714 50%, #463714 100%) 1 stretch;
      border-image-slice: 1 1 0 1;
      width: 100%;
      height: 100%;
      visibility: visible;
      z-index: 2;
      pointer-events: none;
    }
    
    .${PANEL_CLASS} .lc-flyout-content {
      position: relative;
    }

    .${PANEL_CLASS} .chroma-information {
      background-size: cover;
      border-bottom: thin solid #463714;
      flex-grow: 1;
      height: 315px;
      position: relative;
      width: 100%;
      z-index: 1;
    }

    .${PANEL_CLASS} .chroma-information-image {
      background-repeat: no-repeat;
      background-size: contain;
      bottom: 0;
      left: 0;
      position: absolute;
      right: 0;
      top: 0;
    }

    .${PANEL_CLASS} .child-skin-name {
      bottom: 10px;
      color: #f7f0de;
      font-family: "LoL Display", "Times New Roman", Times, Baskerville, Georgia, serif;
      font-size: 24px;
      font-weight: 700;
      position: absolute;
      text-align: center;
      width: 100%;
    }

    .${PANEL_CLASS} .chroma-selection {
      pointer-events: all;
      height: 100%;
      overflow: auto;
      transform: translateZ(0);
      -webkit-mask-box-image-source: url("/fe/lol-static-assets/images/uikit/scrollable/scrollable-content-gradient-mask-bottom.png");
      -webkit-mask-box-image-slice: 0 8 18 0 fill;
      align-items: center;
      display: flex;
      flex-direction: row;
      flex-grow: 0;
      flex-wrap: wrap;
      justify-content: center;
      max-height: 92px;
      min-height: 40px;
      padding: 7px 0;
      width: 100%;
      position: relative;
      z-index: 1;
    }

    .${PANEL_CLASS}[data-no-button] .chroma-selection {
      pointer-events: none;
      cursor: default;
    }

    .${PANEL_CLASS} .chroma-selection ul {
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-direction: row;
      flex-wrap: wrap;
      align-items: center;
      justify-content: center;
      gap: 0;
      width: 100%;
    }

    .${PANEL_CLASS} .chroma-selection li {
      list-style: none;
      margin: 2px 4px;
      padding: 0;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .${PANEL_CLASS} .chroma-skin-button {
      pointer-events: all;
      align-items: center;
      border-radius: 50%;
      box-shadow: 0 0 2px #010a13;
      border: none;
      display: flex;
      height: 26px;
      width: 26px;
      min-width: 26px;
      min-height: 26px;
      max-width: 26px;
      max-height: 26px;
      aspect-ratio: 1 / 1;
      justify-content: center;
      margin: 0;
      padding: 0;
      cursor: pointer;
      box-sizing: border-box;
      background: transparent !important;
      background-color: transparent !important;
      flex: 0 0 26px;
      transform: scale(1);
    }

    .${PANEL_CLASS}[data-no-button] .chroma-skin-button {
      pointer-events: none !important;
      cursor: default !important;
    }

    .${PANEL_CLASS} .chroma-skin-button:not(.locked) {
      cursor: pointer;
      opacity: 1 !important;
    }

    .${PANEL_CLASS} .chroma-skin-button.locked {
      opacity: 1 !important;
      cursor: pointer;
    }

    .${PANEL_CLASS} .chroma-skin-button .contents {
      pointer-events: all;
      align-items: center;
      border: 2px solid #010a13;
      border-radius: 50%;
      display: flex;
      height: 18px;
      width: 18px;
      min-width: 18px;
      min-height: 18px;
      max-width: 18px;
      max-height: 18px;
      aspect-ratio: 1 / 1;
      justify-content: center;
      background: linear-gradient(135deg, #27211C 0%, #27211C 50%, #27211C 50%, #27211C 100%);
      box-shadow: 0 0 0 2px transparent;
      opacity: 1 !important;
      transform: scale(1);
    }

    .${PANEL_CLASS} .chroma-skin-button.selected .contents,
    .${PANEL_CLASS} .chroma-skin-button:hover .contents {
      box-shadow: 0 0 0 2px #c89b3c;
      transform: scale(1);
    }
    
    .${PANEL_CLASS} .chroma-skin-button.locked:hover:not([purchase-disabled]) {
      opacity: 1 !important;
    }
    
    .${PANEL_CLASS} .chroma-skin-button.locked.purchase-disabled {
      opacity: 1 !important;
      pointer-events: none;
    }
  `;

  function emitBridgeLog(event, data = {}, level) {
    try {
      if (bridge) {
        bridge.send({
          type: "chroma-log",
          source: "LU-ChromaWheel",
          event,
          level,
          data,
          timestamp: Date.now(),
        });
      }
    } catch (error) {
      console.debug(`${LOG_PREFIX} Failed to emit bridge log`, error);
    }
  }

  const pendingLocalPreviews = new Map();
  const pendingLocalAssets = new Map();

  function handleLocalPreviewUrl(data) {
    const { championId, skinId, chromaId, url } = data;
    log.debug(
      `[ChromaWheel] Received local preview URL: ${url} for chroma ${chromaId}`
    );

    const pending = pendingLocalPreviews.get(chromaId);
    if (pending && pending.chromaImage) {
      pending.chromaImage.style.background = "";
      pending.chromaImage.style.backgroundImage = `url('${url}')`;
      pending.chromaImage.style.backgroundSize = "contain";
      pending.chromaImage.style.backgroundPosition = "center";
      pending.chromaImage.style.backgroundRepeat = "no-repeat";
      pending.chromaImage.style.display = "";
      log.debug(`[ChromaWheel] Applied local preview URL to chroma image`);
    }

    pendingLocalPreviews.delete(chromaId);
  }

  function handleLocalAssetUrl(data) {
    let { assetPath, chromaId, url } = data;
    if (url && typeof url === 'string') {
      url = url.replace('localhost', '127.0.0.1');
    }
    log.debug(
      `[ChromaWheel] Received local asset URL: ${url} for chroma ${chromaId}`
    );

    if (assetPath === ARAM_BACKGROUND_ASSET_PATH && url) {
      aramBackgroundImageUrl = url;
      aramBackgroundRequestPending = false;

      if (currentChromaInfoElement) {
        currentChromaInfoElement.style.backgroundImage = `url('${url}')`;
        log.debug(
          "[ChromaWheel] Applied ARAM background image to chroma panel"
        );
      }
    }

    const pending = pendingLocalAssets.get(chromaId);
    if (pending && pending.contents) {
      pending.contents.style.background = "";
      pending.contents.style.backgroundImage = `url('${url}')`;
      pending.contents.style.backgroundSize = "contain";
      pending.contents.style.backgroundPosition = "center";
      pending.contents.style.backgroundRepeat = "no-repeat";
      pending.contents.style.backgroundColor = "";

      pending.contents.setAttribute("data-last-chroma-id", String(chromaId));

      log.debug(
        `[ChromaWheel] Applied local asset URL to button icon for chroma ${chromaId}`
      );
    }

    pendingLocalAssets.delete(chromaId);
  }

  function handleChromaStateUpdate(data) {
    pythonChromaState = {
      selectedChromaId: data.selectedChromaId,
      chromaColor: data.chromaColor,
      chromaColors: data.chromaColors,
      currentSkinId: data.currentSkinId,
    };

    log.info(
      `[ChromaWheel] Received chroma state from Python: selectedChromaId=${data.selectedChromaId}, chromaColor=${data.chromaColor}`
    );

    const getButtonIconPathForElementalist = (chromaId) => {
      if (chromaId === 99007 || (chromaId >= 99991 && chromaId <= 99999)) {
        return getElementalistButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForMordekaiser = (chromaId) => {
      return null;
    };

    const getButtonIconPathForMorgana = (chromaId) => {
      return null;
    };

    if (data.selectedChromaId && data.chromaColor) {
      const buttonIconPath =
        getButtonIconPathForElementalist(data.selectedChromaId) ||
        (selectedChromaData && selectedChromaData.id === data.selectedChromaId
          ? selectedChromaData.buttonIconPath
          : null);
      selectedChromaData = {
        id: data.selectedChromaId,
        primaryColor: data.chromaColor,
        colors: data.chromaColors || [data.chromaColor],
        name: "Selected",
        buttonIconPath: buttonIconPath,
      };
    } else if (data.selectedChromaId) {
      let foundChroma = null;

      let baseSkinId =
        data.baseSkinId || data.currentSkinId || skinMonitorState?.skinId;

      if (baseSkinId && chromaParentMap.has(baseSkinId)) {
        baseSkinId = chromaParentMap.get(baseSkinId);
        log.debug(
          `[ChromaWheel] Found base skin ID ${baseSkinId} for chroma ${data.currentSkinId} from chromaParentMap`
        );
      }

      if (!baseSkinId && chromaParentMap.has(data.selectedChromaId)) {
        baseSkinId = chromaParentMap.get(data.selectedChromaId);
        log.debug(
          `[ChromaWheel] Found base skin ID ${baseSkinId} for selected chroma ${data.selectedChromaId} from chromaParentMap`
        );
      }

      if (
        data.selectedChromaId === 99007 ||
        (data.selectedChromaId >= 99991 && data.selectedChromaId <= 99999)
      ) {
        const baseFormId = 99007;
        const luxChampionId = 99;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getElementalistButtonIconPath(baseFormId),
          };
        } else {
          const forms = getElementalistForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getElementalistButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getElementalistButtonIconPath(
                data.selectedChromaId
              ),
            };
          }
        }
        log.debug(
          `[ChromaWheel] Elementalist Lux form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else {
        if (!baseSkinId && Number.isFinite(data.selectedChromaId)) {
          baseSkinId = skinMonitorState?.skinId;
          if (baseSkinId && chromaParentMap.has(baseSkinId)) {
            baseSkinId = chromaParentMap.get(baseSkinId);
          }
        }

        if (baseSkinId) {
          const cachedChromas = getCachedChromasForSkin(baseSkinId);
          foundChroma = cachedChromas.find(
            (c) => c.id === data.selectedChromaId
          );
          log.debug(
            `[ChromaWheel] Looking for chroma ${data.selectedChromaId
            } in base skin ${baseSkinId}, found: ${foundChroma ? "yes" : "no"}`
          );
        }

        if (foundChroma && foundChroma.primaryColor) {
          const buttonIconPath =
            foundChroma.buttonIconPath ||
            (selectedChromaData &&
              selectedChromaData.id === data.selectedChromaId
              ? selectedChromaData.buttonIconPath
              : null);
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: foundChroma.primaryColor,
            colors: foundChroma.colors || [foundChroma.primaryColor],
            name: foundChroma.name || "Selected",
            buttonIconPath: buttonIconPath,
          };
          log.debug(
            `[ChromaWheel] Found chroma color from cache: ${foundChroma.primaryColor}`
          );
        } else {
          if (
            selectedChromaData &&
            selectedChromaData.id === data.selectedChromaId
          ) {
            log.debug(
              `[ChromaWheel] Keeping existing selectedChromaData for chroma ${data.selectedChromaId}`
            );
            selectedChromaData.id = data.selectedChromaId;
            if (!selectedChromaData.buttonIconPath) {
              selectedChromaData.buttonIconPath = null;
            }
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Default",
              buttonIconPath: null,
            };
            log.debug(
              `[ChromaWheel] Could not find chroma color for ${data.selectedChromaId}, using default`
            );
          }
        }
      }
    } else {
      let buttonIconPath = null;
      if (
        data.currentSkinId === 99007 ||
        (data.currentSkinId >= 99991 && data.currentSkinId <= 99999)
      ) {
        buttonIconPath = getElementalistButtonIconPath(data.currentSkinId);
      }

      selectedChromaData = {
        id: data.currentSkinId || null,
        primaryColor: null,
        colors: [],
        name: "Default",
        buttonIconPath: buttonIconPath,
      };
    }

    updateChromaButtonColor();
  }

  function resetFrontendSessionState(reason) {
    skinMonitorState = null;
    pythonChromaState = null;
    selectedChromaData = null;
    championLocked = false;

    const existingPanel = document.getElementById(PANEL_ID);
    if (existingPanel) {
      existingPanel.remove();
    }

    document.querySelectorAll(BUTTON_SELECTOR).forEach((button) => {
      button.remove();
    });

    emitBridgeLog("session_state_reset", { reason });
  }

  function handlePhaseChangeFromPython(data) {
    try {
      const phase = data.phase;
      const gameMode = data.gameMode;
      const mapId = data.mapId;
      const previousPhase = currentPhase;
      currentPhase = phase;

      if (phase === "ChampSelect") {
        if (previousPhase && previousPhase !== "ChampSelect") {
          resetFrontendSessionState("phase-entry");
        }

        const isAram =
          mapId === 12 ||
          (typeof gameMode === "string" && gameMode.toUpperCase() === "ARAM");

        isAramFromPython = Boolean(isAram);
      } else if (phase === "FINALIZATION") {
        const isAram =
          mapId === 12 ||
          (typeof gameMode === "string" && gameMode.toUpperCase() === "ARAM");

        isAramFromPython = Boolean(isAram);
      } else {
        if (
          previousPhase === "ChampSelect" ||
          previousPhase === "FINALIZATION"
        ) {
          resetFrontendSessionState("phase-exit");
        }
        isAramFromPython = false;
      }

      if (phase === "InProgress") {
        stopObserver();
      } else {
        startObserver();
      }
    } catch (e) {
      log.warn("Could not switch the skin observer for this phase", String(e));
    }
  }

  function requestAramBackgroundImage() {
    if (aramBackgroundImageUrl || aramBackgroundRequestPending) {
      return;
    }

    aramBackgroundRequestPending = true;

    const payload = {
      type: "request-local-asset",
      assetPath: ARAM_BACKGROUND_ASSET_PATH,
      timestamp: Date.now(),
    };

    log.debug("[ChromaWheel] Requesting ARAM background image from Python", {
      assetPath: ARAM_BACKGROUND_ASSET_PATH,
    });

    if (bridge) {
      bridge.send(payload);
    } else {
      aramBackgroundRequestPending = false;
      log.debug("[ChromaWheel] Bridge not available for ARAM background request");
    }
  }

  const reportedFailures = new Set();
  function reportOnce(where, error) {
    if (reportedFailures.has(where)) return;
    reportedFailures.add(where);
    log.warn(`${where} failed`, String(error));
  }

  const log = {
    info: (msg, extra) => {
      console.log(`${LOG_PREFIX} ${msg}`, extra ?? "");
      emitBridgeLog("info", { message: msg, data: extra }, "info");
    },
    warn: (msg, extra) => {
      console.warn(`${LOG_PREFIX} ${msg}`, extra ?? "");
      emitBridgeLog("warn", { message: msg, data: extra }, "warn");
    },
    debug: (msg, extra) => {
      console.debug(`${LOG_PREFIX} ${msg}`, extra ?? "");
      emitBridgeLog("debug", { message: msg, data: extra }, "debug");
    },
    error: (msg, extra) => {
      console.error(`${LOG_PREFIX} ${msg}`, extra ?? "");
      emitBridgeLog("error", { message: msg, data: extra }, "error");
    },
  };

  function getNumericId(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      return value;
    }
    if (typeof value === "string" && value.trim() !== "") {
      const parsed = parseInt(value, 10);
      if (!Number.isNaN(parsed)) {
        return parsed;
      }
    }
    return null;
  }

  function extractSkinIdFromData(skinData) {
    if (!skinData || typeof skinData !== "object") {
      return null;
    }
    const candidates = [
      skinData.skinId,
      skinData.id,
      skinData.skin?.skinId,
      skinData.skin?.id,
      skinData.championSkinId,
      skinData.parentSkinId,
    ];
    for (const candidate of candidates) {
      const numeric = getNumericId(candidate);
      if (numeric !== null) {
        return numeric;
      }
    }
    return null;
  }

  function extractSkinIdFromElement(element) {
    if (!element) {
      return null;
    }
    const direct = element.getAttribute?.("data-skin-id");
    if (direct) {
      return getNumericId(direct);
    }
    const nested = element
      .querySelector?.("[data-skin-id]")
      ?.getAttribute("data-skin-id");
    if (nested) {
      return getNumericId(nested);
    }
    return null;
  }

  function getSkinIdFromContext(skinData, element) {
    return extractSkinIdFromData(skinData) ?? extractSkinIdFromElement(element);
  }

  function getChampionIdFromContext(skinData, skinId, element) {
    if (skinData && Number.isFinite(skinData.championId)) {
      return skinData.championId;
    }

    if (element?.dataset?.championId) {
      const attrId = getNumericId(element.dataset.championId);
      if (Number.isFinite(attrId)) {
        return attrId;
      }
    }

    const championElement = element?.closest?.("[data-champion-id]");
    if (championElement) {
      const attrId = getNumericId(
        championElement.getAttribute("data-champion-id")
      );
      if (Number.isFinite(attrId)) {
        return attrId;
      }
    }

    if (Number.isFinite(skinId)) {
      const mappedChampion = skinToChampionMap.get(skinId);
      if (Number.isFinite(mappedChampion)) {
        return mappedChampion;
      }

      const inferred = Math.floor(skinId / 1000);
      if (Number.isFinite(inferred) && inferred > 0) {
        return inferred;
      }
    }

    return null;
  }

  function isElementalistFormSkinId(skinId) {
    return Number.isFinite(skinId) && skinId >= 99991 && skinId <= 99999;
  }

  function getElementalistForms() {
    const forms = [
      {
        id: 99991,
        name: "Air",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Air.zip",
      },
      {
        id: 99992,
        name: "Dark",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Dark.zip",
      },
      {
        id: 99993,
        name: "Ice",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Ice.zip",
      },
      {
        id: 99994,
        name: "Magma",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Magma.zip",
      },
      {
        id: 99995,
        name: "Mystic",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Mystic.zip",
      },
      {
        id: 99996,
        name: "Nature",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Nature.zip",
      },
      {
        id: 99997,
        name: "Storm",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Storm.zip",
      },
      {
        id: 99998,
        name: "Water",
        colors: [],
        form_path: "Lux/Forms/Lux Elementalist Water.zip",
      },
      {
        id: 99999,
        name: "Fire",
        colors: [],
        form_path: "Lux/Forms/Elementalist Lux Fire.zip",
      },
    ];
    log.debug(
      `[getElementalistForms] Created ${forms.length} Elementalist Lux Forms with fake IDs (99991-99999)`
    );
    return forms;
  }

  function getMordekaiserForms() {
    const forms = [
      {
        id: 82998,
        name: "Form 1",
        colors: [],
        form_path: "Mordekaiser/Forms/Sahn Uzal Mordekaiser Form 1.zip",
      },
      {
        id: 82999,
        name: "Form 2",
        colors: [],
        form_path: "Mordekaiser/Forms/Sahn Uzal Mordekaiser Form 2.zip",
      },
    ];
    log.debug(
      `[getMordekaiserForms] Created ${forms.length} Sahn Uzal Mordekaiser Forms with real IDs (82998, 82999)`
    );
    return forms;
  }

  function getMorganaForms() {
    const forms = [
      {
        id: 25999,
        name: "Form 1",
        colors: [],
        form_path: "Morgana/Forms/Spirit Blossom Morgana Form 1.zip",
      },
    ];
    log.debug(
      `[getMorganaForms] Created ${forms.length} Spirit Blossom Morgana Forms with real ID (25999)`
    );
    return forms;
  }

  function getLocalPreviewPath(championId, skinId, chromaId, isBase = false) {
    if (!Number.isFinite(championId) || !Number.isFinite(skinId)) {
      return null;
    }

    const previewId = isBase ? skinId : chromaId;
    const path = `local-preview://${championId}/${skinId}/${previewId}/${previewId}.png`;
    return path;
  }

  function getElementalistButtonIconPath(formId) {
    const path = `local-asset://elementalist_buttons/${formId}.png`;
    return path;
  }

  function getMordekaiserButtonIconPath(formId) {
    const path = `local-asset://mordekaiser_buttons/${formId}.png`;
    return path;
  }

  function getMorganaButtonIconPath(formId) {
    const path = `local-asset://morgana_buttons/${formId}.png`;
    return path;
  }

  function isSpecialBaseSkin(skinId) {
    return (
      Number.isFinite(skinId) &&
      (SPECIAL_BASE_SKIN_IDS.has(skinId) || skinId === 99007)
    );
  }

  function isMordekaiser(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 82054 || skinId === 82998 || skinId === 82999)
    );
  }

  function isMorgana(skinId) {
    return Number.isFinite(skinId) && (skinId === 25080 || skinId === 25999);
  }

  function isSpecialChromaSkin(skinId) {
    return (
      Number.isFinite(skinId) &&
      (SPECIAL_CHROMA_SKIN_IDS.has(skinId) || isElementalistFormSkinId(skinId))
    );
  }

  function isLikelyChromaId(skinId) {
    if (!Number.isFinite(skinId)) {
      return false;
    }
    if (isSpecialChromaSkin(skinId)) {
      return true;
    }
    if (chromaParentMap.has(skinId)) {
      return true;
    }
    return skinId >= 1000000;
  }

  function getChildSkinsFromData(skinData) {
    if (!skinData || typeof skinData !== "object") {
      return [];
    }

    const candidates = [
      skinData.childSkins,
      skinData.skin?.childSkins,
      skinData.skin?.chromas,
      Array.isArray(skinData.chromas) ? skinData.chromas : null,
      skinData.chromaDetails,
    ];

    for (const candidate of candidates) {
      if (Array.isArray(candidate) && candidate.length > 0) {
        return candidate;
      }
    }

    return [];
  }

  function markSkinHasChromas(skinId, hasChromas) {
    const numericId = getNumericId(skinId);
    if (!Number.isFinite(numericId)) {
      return;
    }
    skinChromaCache.set(numericId, Boolean(hasChromas));
  }
  function hasKnownChromas(skinId) {
    const numericId = getNumericId(skinId);
    if (!Number.isFinite(numericId)) {
      return false;
    }

    if (isSpecialBaseSkin(numericId) || isSpecialChromaSkin(numericId)) {
      return true;
    }

    if (skinChromaCache.get(numericId)) {
      return true;
    }

    const baseSkinId = chromaParentMap.get(numericId);
    return Number.isFinite(baseSkinId)
      ? Boolean(
          isSpecialBaseSkin(baseSkinId) || skinChromaCache.get(baseSkinId)
        )
      : false;
  }

  function registerChromaChildren(baseSkinId, childSkins) {
    const numericBaseId = getNumericId(baseSkinId);
    if (!Number.isFinite(numericBaseId) || !Array.isArray(childSkins)) {
      return;
    }
    markSkinHasChromas(numericBaseId, true);
    childSkins.forEach((child) => {
      const childId = extractSkinIdFromData(child);
      if (Number.isFinite(childId)) {
        chromaParentMap.set(childId, numericBaseId);
        markSkinHasChromas(childId, true);
      }
    });
  }

  function getCachedChromasForSkin(skinId) {
    const numericId = getNumericId(skinId);
    if (!Number.isFinite(numericId)) {
      log.debug(`[getCachedChromasForSkin] Invalid skin ID: ${skinId}`);
      return [];
    }

    const championId = skinToChampionMap.get(numericId);
    if (!Number.isFinite(championId)) {
      log.debug(
        `[getCachedChromasForSkin] No champion ID found for skin ${numericId}`
      );
      return [];
    }

    const championCache = championSkinCache.get(championId);
    if (!championCache) {
      log.debug(
        `[getCachedChromasForSkin] No champion cache found for champion ${championId}`
      );
      return [];
    }

    const entry = championCache.get(numericId);
    if (!entry || !Array.isArray(entry.chromas)) {
      log.debug(
        `[getCachedChromasForSkin] No chromas entry found for skin ${numericId} in champion ${championId} cache`
      );
      return [];
    }

    log.debug(
      `[getCachedChromasForSkin] Found ${entry.chromas.length} chromas for skin ${numericId}`
    );

    entry.chromas.forEach((chroma) => {
      if (chroma.id && Number.isFinite(chroma.id) && chroma.id !== numericId) {
        if (!chromaParentMap.has(chroma.id)) {
          chromaParentMap.set(chroma.id, numericId);
          log.debug(
            `[getCachedChromasForSkin] Registered chroma ${chroma.id} -> base skin ${numericId} in chromaParentMap`
          );
        }
      }
    });

    return entry.chromas.map((chroma) => ({ ...chroma }));
  }

  function defaultChromaImagePath(skinData, championId, baseSkinId) {
    const numericId = getNumericId(baseSkinId);
    const describes = (skin) =>
      skin && getNumericId(skin.id) === numericId && (skin.chromaPath || skin.chromaPreviewPath);
    const own = describes(skinData);
    if (own) {
      return own;
    }
    const cachedChampionId = Number.isFinite(numericId) ? skinToChampionMap.get(numericId) : null;
    const cached = championSkinCache.get(
      Number.isFinite(cachedChampionId) ? cachedChampionId : championId
    )?.get(numericId)?.rawSkin;
    const known = describes(cached);
    if (known) {
      return known;
    }
    return championId && baseSkinId
      ? `/lol-game-data/assets/v1/champion-chroma-images/${championId}/${baseSkinId}.png`
      : null;
  }

  function resolveBaseSkinId(skinId) {
    const numericId = getNumericId(skinId);
    if (!Number.isFinite(numericId)) {
      return skinId;
    }

    const mappedBaseId = chromaParentMap.get(numericId);
    if (Number.isFinite(mappedBaseId)) {
      return mappedBaseId;
    }

    for (const championCache of championSkinCache.values()) {
      if (!(championCache instanceof Map)) {
        continue;
      }
      for (const [candidateBaseId, entry] of championCache.entries()) {
        if (!entry || !Array.isArray(entry.chromas)) {
          continue;
        }
        const matchingChroma = entry.chromas.find((chroma) => {
          const chromaId =
            extractSkinIdFromData(chroma) ?? getNumericId(chroma?.id);
          return chromaId === numericId;
        });
        if (matchingChroma) {
          const resolvedBaseId = getNumericId(candidateBaseId);
          if (Number.isFinite(resolvedBaseId)) {
            chromaParentMap.set(numericId, resolvedBaseId);
            return resolvedBaseId;
          }
        }
      }
    }

    return numericId;
  }

  function fetchChampionEndpoint(endpoint) {
    return window
      .fetch(endpoint, {
        method: "GET",
        credentials: "include",
      })
      .then((response) => {
        if (!response || !response.ok) {
          throw new Error(
            `HTTP ${response ? response.status : "NO_RESPONSE"} for ${endpoint}`
          );
        }
        return response.json();
      });
  }

  function requestChampionDataSequentially(endpoints, index = 0) {
    if (index >= endpoints.length) {
      return Promise.resolve(null);
    }
    const endpoint = endpoints[index];
    return fetchChampionEndpoint(endpoint)
      .then((data) => {
        if (data && Array.isArray(data.skins)) {
          return data;
        }
        throw new Error("Invalid champion data");
      })
      .catch((err) => {
        log.debug(`Failed to fetch champion data from ${endpoint}`, err);
        return requestChampionDataSequentially(endpoints, index + 1);
      });
  }

  function storeChampionSkins(championId, skins) {
    const skinMap = new Map();
    if (!Array.isArray(skins)) {
      return;
    }

    skins.forEach((skin) => {
      const skinId = getNumericId(skin?.id);
      if (!Number.isFinite(skinId)) {
        return;
      }

      const chromas = Array.isArray(skin.chromas) ? skin.chromas : [];
      const formattedChromas = chromas.map((chroma, index) => {
        const chromaId =
          getNumericId(chroma?.id) ?? getNumericId(chroma?.skinId) ?? index;
        const imagePath =
          chroma?.chromaPath ||
          chroma?.chromaPreviewPath ||
          chroma?.imagePath ||
          chroma?.splashPath ||
          "";
        const colors = Array.isArray(chroma?.colors) ? chroma.colors : [];
        const primaryColor =
          colors.length > 1 ? colors[1] : colors.length > 0 ? colors[0] : null;
        return {
          id: chromaId,
          name: chroma?.name || chroma?.shortName || `Chroma ${index}`,
          imagePath,
          colors: colors,
          primaryColor: primaryColor,
          locked: !chroma?.ownership?.owned,
          purchaseDisabled: chroma?.purchaseDisabled,
        };
      });

      skinMap.set(skinId, {
        chromas: formattedChromas,
        rawSkin: skin,
      });

      skinToChampionMap.set(skinId, championId);
      const hasChromas =
        formattedChromas.length > 0 || isSpecialBaseSkin(skinId);
      markSkinHasChromas(skinId, hasChromas);
      if (formattedChromas.length > 0) {
        registerChromaChildren(skinId, formattedChromas);
      }
    });

    championSkinCache.set(championId, skinMap);
  }

  function fetchChampionSkinData(championId) {
    if (!Number.isFinite(championId)) {
      return null;
    }

    if (championSkinCache.has(championId)) {
      log.debug(`Champion ${championId} skin data already cached`);
      return Promise.resolve(championSkinCache.get(championId));
    }

    if (pendingChampionRequests.has(championId)) {
      return pendingChampionRequests.get(championId);
    }

    const endpoints = [
      `/lol-game-data/assets/v1/champions/${championId}.json`,
      `/lol-champions/v1/inventories/scouting/champions/${championId}`,
    ];

    log.debug(`Loading champion ${championId} skin data...`);
    const requestPromise = requestChampionDataSequentially(endpoints)
      .then((data) => {
        if (data && Array.isArray(data.skins)) {
          storeChampionSkins(championId, data.skins);
          const cacheEntry = championSkinCache.get(championId);
          log.debug(
            `Champion ${championId} skin data cached (${cacheEntry ? cacheEntry.size : 0
            } skins)`
          );
          return championSkinCache.get(championId);
        }
        return null;
      })
      .catch((err) => {
        log.debug(
          `Failed to load champion ${championId} skin data from all endpoints`,
          err
        );
        return null;
      })
      .finally(() => {
        pendingChampionRequests.delete(championId);
        setTimeout(() => {
          try {
            if (typeof scanSkinSelection === "function") {
              scanSkinSelection();
            }
          } catch (e) {
            log.debug("Rescan after champion fetch failed", e);
          }
        }, 0);
      });

    pendingChampionRequests.set(championId, requestPromise);
    return requestPromise;
  }

  function cacheSkinData(element, skinData) {
    if (!element || !skinData) {
      return;
    }
    try {
      element.__luChromaSkinData = skinData;
    } catch (e) {
      log.debug("Failed to cache skin data", e);
    }
  }

  function getCachedSkinData(element) {
    if (!element) {
      return null;
    }
    if (element.__luChromaSkinData) {
      return element.__luChromaSkinData;
    }
    const skinData = getSkinData(element);
    if (skinData) {
      cacheSkinData(element, skinData);
    }
    return skinData;
  }

  function injectCSS() {
    const styleId = "lu-chroma-button-css";
    if (document.getElementById(styleId)) {
      return;
    }

    const styleTag = document.createElement("style");
    styleTag.id = styleId;
    styleTag.textContent = CSS_RULES;
    document.head.appendChild(styleTag);
    log.debug("injected CSS rules");
  }

  function createFakeButton() {
    const button = document.createElement("div");
    button.className = BUTTON_CLASS;

    const outerMask = document.createElement("div");
    outerMask.className = "outer-mask interactive";

    const frameColor = document.createElement("div");
    frameColor.className = "frame-color";
    frameColor.style.padding = "2px";

    const content = document.createElement("div");
    content.className = "content";
    content.style.background = "";

    const innerMask = document.createElement("div");
    innerMask.className = "inner-mask inner-shadow";
    innerMask.style.width = "calc(100% - 4px)";
    innerMask.style.height = "calc(100% - 4px)";
    innerMask.style.left = "2px";
    innerMask.style.top = "2px";

    frameColor.appendChild(content);
    frameColor.appendChild(innerMask);
    outerMask.appendChild(frameColor);
    button.appendChild(outerMask);

    const handleClick = (e) => {
      e.stopPropagation();
      e.preventDefault();
      log.info("[ChromaWheel] Chroma button clicked!");
      const skinItem = button.closest(
        ".skin-selection-item, .thumbnail-wrapper"
      );
      if (skinItem) {
        const offset = getSkinOffset(skinItem);
        const isSwiftplayActive =
          skinItem.classList.contains("thumbnail-wrapper") &&
          skinItem.classList.contains("active-skin");
        log.info(
          `[ChromaWheel] Skin offset: ${offset}, isSwiftplayActive: ${isSwiftplayActive}`
        );

        if (offset === 2 || isSwiftplayActive) {
          log.info(
            `[ChromaWheel] Found valid skin item (offset=${offset}, swiftplay=${isSwiftplayActive}), opening panel`
          );
          toggleChromaPanel(button, skinItem);
        } else {
          log.info(
            `[ChromaWheel] Skin offset is ${offset}, not 2, and not Swiftplay active. Panel will not open.`
          );
        }
      } else {
        log.warn("[ChromaWheel] Could not find skin item for chroma button");
      }
    };

    button.addEventListener("click", handleClick);
    button.addEventListener("mousedown", (e) => {
      e.stopPropagation();
    });

    return button;
  }

  const ARAM_BACKGROUND_ASSET_PATH = "champ-select-flyout-background-aram.png";
  let aramBackgroundImageUrl = null;
  let aramBackgroundRequestPending = false;
  let currentChromaInfoElement = null;
  let isAramFromPython = false;

  function getGameModeFromEmber() {
    try {
      if (!window.Ember) {
        return null;
      }

      const championSelectEl = document.querySelector(".champion-select");
      if (!championSelectEl) {
        return null;
      }

      if (window.Ember.getOwner) {
        const application = window.Ember.getOwner(championSelectEl);
        if (application) {
          const rootComponent = application.lookup("component:champion-select");
          if (rootComponent) {
            const gameMode = rootComponent.get("gameMode");
            if (gameMode) {
              return gameMode;
            }
          }
        }
      }

      const emberView =
        championSelectEl.__ember_view__ || championSelectEl._view;
      if (emberView) {
        const context = emberView.context || emberView._context;
        if (context) {
          const gameMode =
            context.gameMode ||
            (context.gameflow &&
              context.gameflow.gameData &&
              context.gameflow.gameData.queue &&
              context.gameflow.gameData.queue.gameMode);
          if (gameMode) {
            return gameMode;
          }
        }
      }
    } catch (e) {
      reportOnce("Game mode detection", e);
    }

    return null;
  }

  function isSwiftplayMode() {
    try {
      const gameMode = getGameModeFromEmber();
      if (
        gameMode &&
        (gameMode.toLowerCase().includes("swiftplay") ||
          gameMode === "SWIFTPLAY")
      ) {
        return true;
      }
    } catch (e) {
      reportOnce("Game mode detection", e);
    }
    return false;
  }

  function isAramMode() {
    if (isAramFromPython) {
      return true;
    }

    try {
      const gameMode = getGameModeFromEmber();
      if (
        gameMode &&
        (gameMode.toLowerCase().includes("aram") || gameMode === "ARAM")
      ) {
        return true;
      }
    } catch (e) {
      reportOnce("Game mode detection", e);
    }
    return false;
  }

  function isSessionInitialized() {
    try {
      const timer = document.querySelector(".timer");
      if (timer && timer.textContent && timer.textContent.trim() !== "") {
        return true;
      }

      const skinCarousel = document.querySelector(".skin-selection-carousel");
      if (skinCarousel && skinCarousel.children.length > 0) {
        return true;
      }

      if (window.Ember) {
        const championSelectEl = document.querySelector(".champion-select");
        if (championSelectEl) {
          if (window.Ember.getOwner) {
            const application = window.Ember.getOwner(championSelectEl);
            if (application) {
              const rootComponent = application.lookup(
                "component:champion-select"
              );
              if (rootComponent) {
                const session = rootComponent.get("session");
                if (session && session.timer) {
                  return true;
                }
              }
            }
          }
        }
      }
    } catch (e) {
      reportOnce("Game mode detection", e);
    }
    return false;
  }

  function updateButtonVisibility(button, hasChromas) {
    if (!button) return;

    const shouldShow = Boolean(hasChromas);
    const lastState = button._luLastVisibilityState;
    const willChange = lastState === undefined || lastState !== shouldShow;

    if (willChange) {
      emitBridgeLog("button_visibility_update", {
        shouldShow,
        hasChromas,
        buttonExists: true,
      });
      button._luLastVisibilityState = shouldShow;
    }

    if (shouldShow) {
      button.style.display = "block";
      button.style.visibility = "visible";
      button.style.pointerEvents = "auto";
      button.style.opacity = "1";
      button.style.cursor = "pointer";
      button.removeAttribute("data-hidden");
      const children = button.querySelectorAll("*");
      children.forEach((child) => {
        child.style.pointerEvents = "";
        child.style.cursor = "";
        child.style.visibility = "";
      });
    } else {
      button.style.display = "none";
      button.style.visibility = "hidden";
      button.style.pointerEvents = "none";
      button.style.opacity = "0";
      button.style.cursor = "default";
      button.setAttribute("data-hidden", "true");

      const children = button.querySelectorAll("*");
      children.forEach((child) => {
        child.style.pointerEvents = "none";
        child.style.cursor = "default";
        child.style.visibility = "hidden";
      });

      const existingPanel = document.getElementById(PANEL_ID);
      if (existingPanel) {
        log.info(
          "[ChromaWheel] Button hidden, closing panel and marking as non-interactive"
        );
        existingPanel.setAttribute("data-no-button", "true");
        existingPanel.style.pointerEvents = "none";
        existingPanel.style.cursor = "default";
        setTimeout(() => {
          if (existingPanel.parentNode) {
            existingPanel.remove();
          }
        }, 100);
      }
    }
  }

  function isCurrentSkinItem(skinItem) {
    if (!skinItem) {
      return false;
    }

    if (skinItem.classList.contains("skin-selection-item")) {
      const offset = getSkinOffset(skinItem);
      if (offset === 2) {
        return true;
      }
      if (skinMonitorState?.skinId) {
        const skinData = getCachedSkinData(skinItem);
        const skinId = getSkinIdFromContext(skinData, skinItem);
        if (Number.isFinite(skinId) && skinId === skinMonitorState.skinId) {
          log.debug(
            `[ChromaWheel] Using fallback: skin ${skinId} matches current skin state (offset detection returned ${offset})`
          );
          return true;
        }
      }
    }

    if (skinItem.classList.contains("thumbnail-wrapper")) {
      if (skinItem.classList.contains("active-skin")) {
        return true;
      }
      if (
        skinItem.classList.contains("selected") ||
        skinItem.getAttribute("aria-selected") === "true"
      ) {
        return true;
      }
    }

    return false;
  }

  function doesSkinItemMatchSkinState(skinItem) {
    if (!skinMonitorState?.skinId) {
      return true;
    }
    const skinData = getCachedSkinData(skinItem);
    const skinId = getSkinIdFromContext(skinData, skinItem);
    return Number.isFinite(skinId) && skinId === skinMonitorState.skinId;
  }

  function getSkinItemFromButton(button) {
    return button.closest(".skin-selection-item, .thumbnail-wrapper");
  }

  function hasConfirmedLockedSkinState(state = skinMonitorState) {
    return Boolean(
      state &&
      Number.isFinite(state.skinId) &&
      state.skinId > 0 &&
      Number.isFinite(state.championId) &&
      state.championId > 0
    );
  }

  function maybeInferChampionLockedFromSkinState(state = skinMonitorState) {
    if (championLocked || !hasConfirmedLockedSkinState(state)) {
      return;
    }

    championLocked = true;
    log.info(
      `[ChromaWheel] Inferred champion lock from skin state (champion=${state.championId}, skin=${state.skinId})`
    );

    setTimeout(() => {
      if (typeof scanSkinSelection === "function") {
        scanSkinSelection();
      }
    }, 0);
  }

  function handleChampionLocked(data) {
    const wasLocked = championLocked;
    championLocked = data.locked === true;

    log.debug(
      `[ChromaWheel] Champion lock state updated: ${championLocked} (was: ${wasLocked})`
    );

    if (!championLocked && wasLocked) {
      log.debug(
        "[ChromaWheel] Champion unlocked - removing all chroma buttons"
      );
      const allButtons = document.querySelectorAll(BUTTON_SELECTOR);
      allButtons.forEach((button) => button.remove());
    } else if (championLocked && !wasLocked) {
      log.debug("[ChromaWheel] Champion locked - scanning for chroma buttons");
      setTimeout(() => {
        if (typeof scanSkinSelection === "function") {
          scanSkinSelection();
        }
      }, 100);
    }
  }

  function ownButton(item) {
    return Array.from(item.children || []).find((child) => child.classList.contains(BUTTON_CLASS)) || null;
  }

  const BUTTON_RECREATE_MS = 400;
  const buttonCreatedAt = new WeakMap();

  function ensureFakeButton(skinItem) {
    if (!skinItem) {
      return;
    }

    const isCurrent = isCurrentSkinItem(skinItem);
    const skinData = isCurrent ? getCachedSkinData(skinItem) : null;
    const stateSkinId = getNumericId(skinMonitorState?.skinId);
    const itemSkinId = getSkinIdFromContext(skinData, skinItem);
    const currentSkinId = stateSkinId ?? itemSkinId ?? null;
    const isSwiftplay =
      skinItem.classList.contains("thumbnail-wrapper") &&
      skinItem.classList.contains("active-skin");
    const lockConfirmed = championLocked || hasConfirmedLockedSkinState();
    if (
      !lockConfirmed &&
      !isSwiftplay &&
      (!isCurrent || !Number.isFinite(currentSkinId))
    ) {
      const existingButton = ownButton(skinItem);
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    if (currentSkinId && HOL_SKIN_IDS.has(currentSkinId)) {
      const existingButton = ownButton(skinItem);
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    const hasChromas = Boolean(
      skinMonitorState?.hasChromas ||
      skinData?.chromas?.length ||
      skinData?.childSkins?.length ||
      hasKnownChromas(currentSkinId)
    );

    const championId = getChampionIdFromContext(
      skinData,
      currentSkinId,
      skinItem
    );
    if (
      isCurrent &&
      Number.isFinite(championId) &&
      !championSkinCache.has(championId) &&
      !pendingChampionRequests.has(championId)
    ) {
      fetchChampionSkinData(championId).catch(() => {
      });
    }

    let existingButton = ownButton(skinItem);

    if (isCurrent) {
      const lastLogState = ensureFakeButton._lastLogState;
      const currentLogState = {
        skinId: currentSkinId,
        hasChromas,
        championLocked,
        existingButton: !!existingButton,
      };
      if (
        !lastLogState ||
        lastLogState.skinId !== currentLogState.skinId ||
        lastLogState.hasChromas !== currentLogState.hasChromas ||
        lastLogState.championLocked !== currentLogState.championLocked ||
        lastLogState.existingButton !== currentLogState.existingButton
      ) {
        emitBridgeLog("current_skin_item_found", currentLogState);
        ensureFakeButton._lastLogState = currentLogState;
      }
    }

    if (!isCurrent) {
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    const lastEval = ensureFakeButton._lastEval;
    if (
      !lastEval ||
      lastEval.skinId !== currentSkinId ||
      lastEval.hasChromas !== hasChromas
    ) {
      emitBridgeLog("current_skin_eval", {
        stateSkinId: currentSkinId,
        hasChromas,
        elementClasses: skinItem.className,
      });
      ensureFakeButton._lastEval = { skinId: currentSkinId, hasChromas };
    }

    try {
      if (!existingButton) {
        const createdAt = buttonCreatedAt.get(skinItem);
        if (createdAt !== undefined && Date.now() - createdAt < BUTTON_RECREATE_MS) {
          return;
        }
        buttonCreatedAt.set(skinItem, Date.now());
        const fakeButton = createFakeButton();

        if (
          skinItem.classList.contains("thumbnail-wrapper") &&
          skinItem.classList.contains("active-skin")
        ) {
          skinItem.appendChild(fakeButton);
          existingButton = fakeButton;
          log.debug(
            `[ChromaWheel] Placed button on Swiftplay thumbnail-wrapper for skin ${currentSkinId}`
          );
        } else {
          skinItem.appendChild(fakeButton);
          existingButton = fakeButton;
        }
        log.info(
          `[ChromaWheel] Created chroma button for skin ${currentSkinId} (hasChromas: ${hasChromas})`
        );
        emitBridgeLog("button_created", {
          skinId: currentSkinId,
          hasChromas,
          isSupported: true,
          championLocked: championLocked,
        });
      } else {
        const lastButtonExistsState = ensureFakeButton._lastButtonExistsState;
        if (
          !lastButtonExistsState ||
          lastButtonExistsState.skinId !== currentSkinId ||
          lastButtonExistsState.hasChromas !== hasChromas
        ) {
          log.debug(
            `[ChromaWheel] Button already exists for skin ${currentSkinId}, updating visibility`
          );
          ensureFakeButton._lastButtonExistsState = {
            skinId: currentSkinId,
            hasChromas,
          };
        }
      }

      updateButtonVisibility(existingButton, hasChromas);
    } catch (e) {
      log.warn("Failed to create chroma button", e);
      emitBridgeLog("button_creation_error", { error: String(e) });
    }
  }

  function scanSkinSelection() {
    const skinItems = document.querySelectorAll(".skin-selection-item");
    const thumbnailWrappers = document.querySelectorAll(".thumbnail-wrapper");

    const prevState = scanSkinSelection._lastState;
    const currentState = {
      skinItemsCount: skinItems.length,
      currentSkinId: skinMonitorState?.skinId,
      hasChromas: skinMonitorState?.hasChromas,
    };
    if (
      !prevState ||
      prevState.currentSkinId !== currentState.currentSkinId ||
      prevState.hasChromas !== currentState.hasChromas
    ) {
      emitBridgeLog("scan_skin_selection", {
        ...currentState,
        thumbnailWrappersCount: thumbnailWrappers.length,
      });
      scanSkinSelection._lastState = currentState;
    }

    let currentItemFound = false;
    skinItems.forEach((skinItem) => {
      const offset = getSkinOffset(skinItem);
      if (offset === 2) {
        currentItemFound = true;
        const lastFoundState = scanSkinSelection._lastFoundState;
        const currentFoundState = {
          skinId: skinMonitorState?.skinId,
          hasChromas: skinMonitorState?.hasChromas,
          championLocked: championLocked,
        };
        if (
          !lastFoundState ||
          lastFoundState.skinId !== currentFoundState.skinId ||
          lastFoundState.hasChromas !== currentFoundState.hasChromas ||
          lastFoundState.championLocked !== currentFoundState.championLocked
        ) {
          log.debug(
            `[ChromaWheel] Found current skin item with offset 2, hasChromas: ${skinMonitorState?.hasChromas}, championLocked: ${championLocked}`
          );
          scanSkinSelection._lastFoundState = currentFoundState;
        }
      }
      ensureFakeButton(skinItem);
    });

    if (!currentItemFound && skinItems.length > 0) {
      const warningKey = `${skinItems.length}-${skinMonitorState?.skinId}`;
      const lastWarning = scanSkinSelection._lastWarning;
      if (lastWarning !== warningKey) {
        log.warn(
          `[ChromaWheel] Warning: No skin item with offset 2 found, but ${skinItems.length} items exist`
        );
        scanSkinSelection._lastWarning = warningKey;
      }
    } else if (currentItemFound) {
      scanSkinSelection._lastWarning = null;
    }

    thumbnailWrappers.forEach((thumbnailWrapper) => {
      ensureFakeButton(thumbnailWrapper);
    });
  }

  function isVisible(element) {
    if (!element) {
      return false;
    }
    return element.offsetParent !== null;
  }

  function readCurrentSkinName() {
    if (skinMonitorState?.name) {
      return skinMonitorState.name;
    }

    for (const selector of SKIN_SELECTORS) {
      const nodes = document.querySelectorAll(selector);
      if (!nodes.length) {
        continue;
      }

      let candidate = null;

      nodes.forEach((node) => {
        const name = node.textContent.trim();
        if (!name) {
          return;
        }

        if (isVisible(node)) {
          candidate = name;
        } else if (!candidate) {
          candidate = name;
        }
      });

      if (candidate) {
        return candidate;
      }
    }

    return null;
  }

  function getSkinOffset(skinItem) {
    let offsetMatch = skinItem.className.match(/skin-carousel-offset-(\d+)/);
    if (offsetMatch) {
      return parseInt(offsetMatch[1]);
    }

    let parent = skinItem.parentElement;
    let depth = 0;
    while (parent && depth < 3) {
      offsetMatch = parent.className.match(/skin-carousel-offset-(\d+)/);
      if (offsetMatch) {
        return parseInt(offsetMatch[1]);
      }
      parent = parent.parentElement;
      depth++;
    }

    const emberView = skinItem.closest(".ember-view");
    if (emberView) {
      const view =
        emberView.__ember_view__ ||
        emberView._view ||
        (window.Ember &&
          window.Ember.View.views &&
          window.Ember.View.views[emberView.id]);

      if (view) {
        const context = view.context || view._context || view.get?.("context");
        if (context) {
          const item = context.item || context;
          if (item && typeof item.offset === "number") {
            return item.offset;
          }
        }
      }
    }

    return null;
  }

  function getSkinData(skinItem) {
    const emberView = skinItem.closest(".ember-view");
    if (emberView) {
      const view =
        emberView.__ember_view__ ||
        emberView._view ||
        (window.Ember &&
          window.Ember.View.views &&
          window.Ember.View.views[emberView.id]);

      if (view) {
        const context = view.context || view._context || view.get?.("context");
        if (context) {
          const skin = context.skin || context.item?.skin || context;
          if (skin && (skin.id || skin.skinId)) {
            if (skin.chromas || skin.childSkins) {
              log.debug(
                `[getSkinData] Found chromas in Ember context: ${(skin.chromas || skin.childSkins)?.length || 0
                } chromas`
              );
            }
            return skin;
          }
        }
      }
    }

    const dataId =
      skinItem.getAttribute("data-skin-id") ||
      skinItem.querySelector("[data-skin-id]")?.getAttribute("data-skin-id");
    if (dataId) {
      return { skinId: parseInt(dataId) };
    }

    const thumbnail = skinItem.querySelector(".skin-selection-thumbnail");
    if (thumbnail) {
      const bgImage =
        thumbnail.style.backgroundImage ||
        window.getComputedStyle(thumbnail).backgroundImage;
      const match = bgImage.match(/champion-splashes\/(\d+)\/(\d+)\.jpg/);
      if (match) {
        return {
          championId: parseInt(match[1]),
          skinId: parseInt(match[2]),
        };
      }
    }

    const skinNameElement = skinItem.querySelector(
      ".skin-selection-item-information"
    );
    const name = skinNameElement?.textContent?.trim();

    return name ? { name } : null;
  }

  function markSelectedChroma(chromas, currentSkinId) {
    if (!chromas || chromas.length === 0) {
      return chromas;
    }

    chromas.forEach((c) => (c.selected = false));

    let selectedChromaId = null;
    if (
      pythonChromaState &&
      pythonChromaState.selectedChromaId !== null &&
      pythonChromaState.selectedChromaId !== undefined
    ) {
      selectedChromaId = pythonChromaState.selectedChromaId;
      log.debug(
        `[getChromaData] Using Python's selected chroma ID: ${selectedChromaId}`
      );
    } else {
      selectedChromaId = currentSkinId;
      log.debug(
        `[getChromaData] Using current skin ID as fallback: ${selectedChromaId}`
      );
    }

    const matchingChroma = chromas.find((c) => c.id === selectedChromaId);
    if (matchingChroma) {
      matchingChroma.selected = true;
      log.debug(
        `[getChromaData] Marked chroma ${matchingChroma.id} as selected (ID: ${selectedChromaId})`
      );
    } else {
      const defaultChroma = chromas.find((c) => c.name === "Default");
      if (defaultChroma) {
        defaultChroma.selected = true;
        log.debug(
          `[getChromaData] Marked default chroma ${defaultChroma.id} as selected (no match for ID ${selectedChromaId})`
        );
      } else if (chromas.length > 0) {
        chromas[0].selected = true;
        log.debug(
          `[getChromaData] Marked first chroma ${chromas[0].id} as selected (fallback)`
        );
      }
    }

    return chromas;
  }

  function getChromaData(skinData) {
    if (!skinData) {
      return [];
    }

    const currentSkinId =
      pythonChromaState?.selectedChromaId !== null &&
        pythonChromaState?.selectedChromaId !== undefined
        ? pythonChromaState.selectedChromaId
        : skinMonitorState?.skinId || null;

    const baseSkinId = resolveBaseSkinId(extractSkinIdFromData(skinData));
    const resolvedChampionId =
      getChampionIdFromContext(skinData, baseSkinId, null) ||
      skinData.championId ||
      (Number.isFinite(baseSkinId) ? Math.floor(baseSkinId / 1000) : null);

    if (baseSkinId === 99007 || (99991 <= baseSkinId && baseSkinId <= 99999)) {
      log.debug(
        `[getChromaData] Elementalist Lux detected (base skin: 99007) - using local Forms data`
      );
      const forms = getElementalistForms();
      const baseFormId = 99007;
      const luxChampionId = 99;

      const baseSkinChroma = {
        id: baseFormId,
        name: "Default",
        imagePath: getLocalPreviewPath(
          luxChampionId,
          baseFormId,
          baseFormId,
          true
        ),
        colors: [],
        primaryColor: null,
        selected: false,
        locked: false,
        buttonIconPath: getElementalistButtonIconPath(baseFormId),
      };

      const formList = forms.map((form) => ({
        id: form.id,
        name: form.name,
        imagePath: getLocalPreviewPath(
          luxChampionId,
          baseFormId,
          form.id,
          false
        ),
        colors: form.colors || [],
        primaryColor: null,
        selected: false,
        locked: false,
        buttonIconPath: getElementalistButtonIconPath(form.id),
        form_path: form.form_path,
      }));

      const allChromas = [baseSkinChroma, ...formList];
      return markSelectedChroma(allChromas, currentSkinId);
    }

    if (Array.isArray(skinData.chromas) && skinData.chromas.length > 0) {
      log.debug(
        `[getChromaData] Found ${skinData.chromas.length} chromas directly in skinData (official client method)`
      );
      const baseSkinId = resolveBaseSkinId(extractSkinIdFromData(skinData));
      const championId = getChampionIdFromContext(skinData, baseSkinId, null);

      const defaultImagePath = defaultChromaImagePath(skinData, championId, baseSkinId);

      const baseSkinChroma = {
        id: baseSkinId,
        name: "Default",
        imagePath: defaultImagePath,
        colors: [],
        primaryColor: null,
        selected: false,
        locked: false,
      };

      const chromaList = skinData.chromas.map((chroma, index) => {
        const chromaId =
          extractSkinIdFromData(chroma) ?? chroma.id ?? chroma.skinId ?? index;
        const colors = Array.isArray(chroma?.colors) ? chroma.colors : [];
        const primaryColor =
          colors.length > 1 ? colors[1] : colors.length > 0 ? colors[0] : null;
        return {
          id: chromaId,
          name:
            chroma.name ||
            chroma.shortName ||
            chroma.chromaName ||
            `Chroma ${index}`,
          imagePath:
            chroma.chromaPreviewPath || chroma.imagePath || chroma.chromaPath,
          colors: colors,
          primaryColor: primaryColor,
          selected: false,
          locked: !chroma.ownership?.owned,
          purchaseDisabled: chroma.purchaseDisabled,
        };
      });

      const allChromas = [baseSkinChroma, ...chromaList];
      return markSelectedChroma(allChromas, currentSkinId);
    }

    const childSkins = getChildSkinsFromData(skinData);
    if (childSkins.length > 0) {
      log.debug(
        `[getChromaData] Found ${childSkins.length} child skins in skinData`
      );
      const baseSkinId = resolveBaseSkinId(extractSkinIdFromData(skinData));
      const championId = getChampionIdFromContext(skinData, baseSkinId, null);
      registerChromaChildren(baseSkinId, childSkins);

      const defaultImagePath = defaultChromaImagePath(skinData, championId, baseSkinId);

      const baseSkinChroma = {
        id: baseSkinId,
        name: "Default",
        imagePath: defaultImagePath,
        colors: [],
        primaryColor: null,
        selected: false,
        locked: false,
      };

      const chromaList = childSkins.map((chroma, index) => {
        const chromaId =
          extractSkinIdFromData(chroma) ?? chroma.id ?? chroma.skinId ?? index;
        const colors = Array.isArray(chroma?.colors) ? chroma.colors : [];
        const primaryColor =
          colors.length > 1 ? colors[1] : colors.length > 0 ? colors[0] : null;
        return {
          id: chromaId,
          name: chroma.name || chroma.shortName || `Chroma ${index}`,
          imagePath: chroma.chromaPreviewPath || chroma.imagePath,
          colors: colors,
          primaryColor: primaryColor,
          selected: false,
          locked: !chroma.ownership?.owned,
          purchaseDisabled: chroma.purchaseDisabled,
        };
      });

      const allChromas = [baseSkinChroma, ...chromaList];
      return markSelectedChroma(allChromas, currentSkinId);
    }

    log.debug(
      `[getChromaData] Checking cached chromas for base skin ${baseSkinId}`
    );
    const cachedChromas = getCachedChromasForSkin(baseSkinId);
    if (cachedChromas.length > 0) {
      log.debug(
        `[getChromaData] Found ${cachedChromas.length} cached chromas for skin ${baseSkinId}`
      );
      const championId = getChampionIdFromContext(skinData, baseSkinId, null);

      const defaultImagePath = defaultChromaImagePath(skinData, championId, baseSkinId);

      const baseSkinChroma = {
        id: baseSkinId,
        name: "Default",
        imagePath: defaultImagePath,
        colors: [],
        primaryColor: null,
        selected: false,
        locked: false,
      };
      const allChromas = [
        baseSkinChroma,
        ...cachedChromas.map((chroma, index) => ({
          ...chroma,
          selected: false,
        })),
      ];
      return markSelectedChroma(allChromas, currentSkinId);
    }

    log.debug(
      `[getChromaData] No chromas found in cache for skin ${baseSkinId}, using fallback`
    );
    const fallbackSkinId = baseSkinId ?? skinData.id;
    const effectiveSkinId = getNumericId(fallbackSkinId);
    const fallbackChampionId =
      skinData.championId ||
      getChampionIdFromContext(skinData, effectiveSkinId);
    const finalChampionId =
      fallbackChampionId ||
      (Number.isFinite(effectiveSkinId)
        ? Math.floor(effectiveSkinId / 1000)
        : null);

    if (!Number.isFinite(effectiveSkinId)) {
      log.debug(`[getChromaData] Invalid skin ID: ${fallbackSkinId}`);
      return [];
    }

    const championForImages = finalChampionId;
    if (!championForImages) {
      log.debug(
        `[getChromaData] Could not determine champion ID for skin ${effectiveSkinId}`
      );
      return [];
    }
    const chromas = [];

    chromas.push({
      id: effectiveSkinId,
      name: "Default",
      imagePath: `/lol-game-data/assets/v1/champion-chroma-images/${championForImages}/${effectiveSkinId}000.png`,
      selected: true,
      locked: false,
      colors: [],
      primaryColor: null,
    });

    const hasChromas =
      skinMonitorState?.hasChromas || skinChromaCache.get(effectiveSkinId);
    const numPlaceholders = hasChromas ? 12 : 3;

    const defaultColors = [
      "#DF9117",
      "#2DA130",
      "#BE1E37",
      "#1E90FF",
      "#9370DB",
      "#FF69B4",
      "#FFD700",
      "#00CED1",
      "#FF6347",
      "#32CD32",
      "#FF1493",
      "#4169E1",
    ];

    for (let i = 1; i <= numPlaceholders; i++) {
      const chromaId = effectiveSkinId * 1000 + i;
      const colorIndex = (i - 1) % defaultColors.length;
      chromas.push({
        id: chromaId,
        name: `Chroma ${i}`,
        imagePath: `/lol-game-data/assets/v1/champion-chroma-images/${championForImages}/${chromaId}.png`,
        selected: false,
        locked: true,
        colors: [defaultColors[colorIndex]],
        primaryColor: defaultColors[colorIndex],
      });
    }

    log.debug(
      `[getChromaData] Created ${chromas.length} fallback chromas for skin ${effectiveSkinId}`
    );
    return chromas;
  }

  function createChromaPanel(skinData, chromas, buttonElement) {
    log.info(
      `[ChromaWheel] createChromaPanel called with ${chromas.length} chromas`
    );
    log.debug("createChromaPanel details:", {
      skinData,
      chromas,
      buttonElement,
    });

    if (!buttonElement) {
      log.warn(
        "[ChromaWheel] Cannot create panel: button element not provided"
      );
      return;
    }

    const buttonVisible =
      buttonElement.offsetParent !== null &&
      buttonElement.style.display !== "none" &&
      buttonElement.style.opacity !== "0";
    if (!buttonVisible) {
      log.warn("[ChromaWheel] Cannot create panel: button element not visible");
      return;
    }

    const existingPanel = document.getElementById(PANEL_ID);
    if (existingPanel) {
      existingPanel.remove();
    }

    const panel = document.createElement("div");
    panel.id = PANEL_ID;
    panel.className = PANEL_CLASS;
    panel.style.position = "fixed";
    panel.style.top = "0";
    panel.style.left = "0";
    panel.style.width = "100%";
    panel.style.height = "100%";
    panel.style.zIndex = "10000";
    panel.style.pointerEvents = "none";
    if (!buttonElement || !buttonVisible) {
      panel.setAttribute("data-no-button", "true");
      panel.style.cursor = "default";
    }

    let flyoutFrame;
    try {
      flyoutFrame = document.createElement("lol-uikit-flyout-frame");
      flyoutFrame.className = "flyout";
      flyoutFrame.setAttribute("orientation", "top");
      flyoutFrame.setAttribute("animated", "false");
      flyoutFrame.setAttribute("caretoffset", "undefined");
      flyoutFrame.setAttribute("borderless", "undefined");
      flyoutFrame.setAttribute("caretless", "undefined");
      flyoutFrame.setAttribute("show", "true");
    } catch (e) {
      log.debug("Could not create custom element, using div", e);
      flyoutFrame = document.createElement("div");
      flyoutFrame.className = "flyout";
    }

    flyoutFrame.style.position = "absolute";
    flyoutFrame.style.overflow = "visible";
    flyoutFrame.style.pointerEvents = "all";
    if (!buttonElement || !buttonVisible) {
      flyoutFrame.style.pointerEvents = "none";
      flyoutFrame.style.cursor = "default";
    }

    let flyoutContent;
    try {
      flyoutContent = document.createElement("lc-flyout-content");
    } catch (e) {
      log.debug("Could not create lc-flyout-content, using div", e);
      flyoutContent = document.createElement("div");
      flyoutContent.className = "lc-flyout-content";
    }

    const modal = document.createElement("div");
    modal.className = "champ-select-chroma-modal chroma-view ember-view";

    const border = document.createElement("div");
    border.className = "border";

    const chromaInfo = document.createElement("div");
    chromaInfo.className = "chroma-information";
    currentChromaInfoElement = chromaInfo;

    let bgPath =
      "lol-game-data/assets/content/src/LeagueClient/GameModeAssets/Classic_SRU/img/champ-select-flyout-background.jpg";

    if (isAramMode()) {
      if (aramBackgroundImageUrl) {
        bgPath = aramBackgroundImageUrl;
        log.debug(
          "[ChromaWheel] Using cached ARAM background image for chroma panel"
        );
      } else {
        requestAramBackgroundImage();
        log.debug(
          "[ChromaWheel] ARAM mode detected - requesting ARAM background image"
        );
      }
    }

    chromaInfo.style.backgroundImage = `url('${bgPath}')`;

    const chromaImage = document.createElement("div");
    chromaImage.className = "chroma-information-image";
    if (chromas.length > 0) {
      const selectedChroma = chromas.find((c) => c.selected) || chromas[0];
      updateChromaPreview(selectedChroma, chromaImage);

      selectedChromaData = {
        id: selectedChroma.id,
        primaryColor:
          selectedChroma.primaryColor ||
          selectedChroma.colors?.[1] ||
          selectedChroma.colors?.[0] ||
          null,
        colors: selectedChroma.colors || [],
        name: selectedChroma.name,
        buttonIconPath: selectedChroma.buttonIconPath || null,
      };
    } else {
      chromaImage.style.display = "none";
    }

    const skinName = document.createElement("div");
    skinName.className = "child-skin-name";
    const displayName =
      skinMonitorState?.name ||
      readCurrentSkinName() ||
      skinData.name ||
      skinData.championName ||
      (skinData.championId ? `Champion ${skinData.championId}` : "Champion");
    skinName.textContent = displayName;

    const disabledNotification = document.createElement("div");
    disabledNotification.className = "child-skin-disabled-notification";

    skinName.appendChild(disabledNotification);
    chromaInfo.appendChild(chromaImage);
    chromaInfo.appendChild(skinName);

    let scrollable;
    try {
      scrollable = document.createElement("lol-uikit-scrollable");
      scrollable.className = "chroma-selection";
      scrollable.setAttribute("overflow-masks", "enabled");
    } catch (e) {
      log.debug("Could not create scrollable, using div", e);
      scrollable = document.createElement("div");
      scrollable.className = "chroma-selection";
      scrollable.style.overflowY = "auto";
      scrollable.style.maxHeight = "92px";
    }

    const chromaList = document.createElement("ul");
    chromaList.style.listStyle = "none";
    chromaList.style.margin = "0";
    chromaList.style.padding = "0";
    chromaList.style.display = "flex";
    chromaList.style.flexDirection = "row";
    chromaList.style.flexWrap = "wrap";
    chromaList.style.alignItems = "center";
    chromaList.style.justifyContent = "center";
    chromaList.style.gap = "0";
    chromaList.style.width = "100%";

    let hoveredChromaId = null;
    const resetToSelectedPreview = () => {
      const selectedChroma = chromas.find((c) => c.selected);
      if (selectedChroma && hoveredChromaId === null) {
        updateChromaPreview(selectedChroma, chromaImage);
      }
    };

    let buttonCount = 0;
    chromas.forEach((chroma, index) => {
      const listItem = document.createElement("li");
      listItem.style.listStyle = "none";
      listItem.style.margin = "0";
      listItem.style.padding = "0";
      listItem.style.display = "flex";
      listItem.style.alignItems = "center";
      listItem.style.justifyContent = "center";

      const emberView = document.createElement("div");
      emberView.className = "ember-view";

      const chromaButton = document.createElement("div");
      chromaButton.className = `chroma-skin-button ${chroma.locked ? "locked" : ""
        } ${chroma.selected ? "selected" : ""} ${chroma.purchaseDisabled ? "purchase-disabled" : ""
        }`;

      const contents = document.createElement("div");
      contents.className = "contents";

      if (
        chroma.buttonIconPath &&
        chroma.buttonIconPath.startsWith("local-asset://")
      ) {
        const iconPath = chroma.buttonIconPath.replace("local-asset://", "");

        if (bridge) bridge.send({
          type: "request-local-asset",
          assetPath: iconPath,
          chromaId: chroma.id,
          timestamp: Date.now(),
        });

        pendingLocalAssets.set(chroma.id, { contents, chroma });

        log.debug(
          `[ChromaWheel] Requested local button icon: ${iconPath} for chroma ${chroma.id}`
        );

        contents.style.background = "";
        contents.style.backgroundImage = "";
        contents.style.backgroundColor = "#1e2328";
        contents.style.backgroundSize = "cover";
        contents.style.backgroundPosition = "center";
        contents.style.backgroundRepeat = "no-repeat";
        log.debug(
          `[ChromaWheel] Button ${index + 1}: ${chroma.name
          } - using local button icon (placeholder until Python serves)`
        );
      } else {
        const isDefaultButton =
          chroma.name === "Default" &&
          !chroma.primaryColor &&
          !chroma.colors?.length;

        if (isDefaultButton) {
          contents.style.background =
            "linear-gradient(135deg, #f0e6d2, #f0e6d2 48%, #be1e37 0, #be1e37 52%, #f0e6d2 0, #f0e6d2)";
          contents.style.backgroundSize = "cover";
          contents.style.backgroundPosition = "center";
          contents.style.backgroundRepeat = "no-repeat";
          log.debug(
            `[ChromaWheel] Button ${index + 1}: ${chroma.name
            } - using default gradient`
          );
        } else {
          const primaryColor =
            chroma.primaryColor || chroma.colors?.[1] || chroma.colors?.[0];
          if (primaryColor) {
            const color = primaryColor.startsWith("#")
              ? primaryColor
              : `#${primaryColor}`;
            contents.style.backgroundColor = color;
            contents.style.background = color;
            log.debug(
              `[ChromaWheel] Button ${index + 1}: ${chroma.name
              } with color ${color}`
            );
          } else if (chroma.imagePath) {
            contents.style.background = `url('${chroma.imagePath}')`;
            contents.style.backgroundSize = "cover";
            contents.style.backgroundPosition = "center";
            contents.style.backgroundRepeat = "no-repeat";
            log.debug(
              `[ChromaWheel] Button ${index + 1}: ${chroma.name} with image ${chroma.imagePath
              }`
            );
          } else {
            contents.style.background =
              "linear-gradient(135deg, #f0e6d2 0%, #f0e6d2 50%, #f0e6d2 50%, #f0e6d2 100%)";
            contents.style.backgroundSize = "cover";
            contents.style.backgroundPosition = "center";
            contents.style.backgroundRepeat = "no-repeat";
            log.debug(
              `[ChromaWheel] Button ${index + 1}: ${chroma.name
              } - no color or image, using default`
            );
          }
        }
      }

      chromaButton.appendChild(contents);
      emberView.appendChild(chromaButton);
      listItem.appendChild(emberView);
      chromaList.appendChild(listItem);
      buttonCount++;

      const handleClick = (e) => {
        e.stopPropagation();
        e.preventDefault();
        log.info(
          `[ChromaWheel] Chroma button clicked: ${chroma.name} (ID: ${chroma.id}, locked: ${chroma.locked})`
        );
        playChromaClickSound();
        selectChroma(chroma, chromas, chromaImage, chromaButton, scrollable);
      };
      chromaButton.addEventListener("click", handleClick);
      contents.addEventListener("click", handleClick);

      chromaButton.addEventListener("mouseenter", (e) => {
        e.stopPropagation();
        hoveredChromaId = chroma.id;
        updateChromaPreview(chroma, chromaImage);
      });

      chromaButton.addEventListener("mouseleave", (e) => {
        e.stopPropagation();
        hoveredChromaId = null;
        setTimeout(() => {
          if (hoveredChromaId === null) {
            resetToSelectedPreview();
          }
        }, 0);
      });
    });

    log.info(`[ChromaWheel] Created ${buttonCount} chroma buttons in panel`);
    scrollable.appendChild(chromaList);

    updateChromaButtonColor();

    scrollable.addEventListener("mouseleave", (e) => {
      hoveredChromaId = null;
      setTimeout(() => {
        if (hoveredChromaId === null) {
          resetToSelectedPreview();
        }
      }, 0);
    });

    modal.appendChild(border);
    modal.appendChild(chromaInfo);
    modal.appendChild(scrollable);
    flyoutContent.appendChild(modal);
    flyoutFrame.appendChild(flyoutContent);
    panel.appendChild(flyoutFrame);

    positionPanel(panel, buttonElement);

    const closeHandler = function closePanelOnOutsideClick(e) {
      if (!panel.isConnected) {
        document.removeEventListener("click", closeHandler);
        return;
      }
      if (
        panel &&
        panel.parentNode &&
        !panel.contains(e.target) &&
        !buttonElement.contains(e.target)
      ) {
        panel.remove();
        document.removeEventListener("click", closeHandler);
      }
    };
    setTimeout(() => {
      document.addEventListener("click", closeHandler);
    }, 100);

    document.body.appendChild(panel);
    log.debug("Panel appended to body", panel);

    panel.offsetHeight;

    setTimeout(() => {
      positionPanel(panel, buttonElement);
    }, 0);

    return panel;
  }

  function positionPanel(panel, buttonElement) {
    if (!panel || !buttonElement) {
      log.warn("Cannot position panel: missing elements");
      return;
    }

    const flyoutFrame = panel.querySelector(".flyout");
    if (!flyoutFrame) {
      log.warn("Cannot position panel: flyout frame not found");
      return;
    }

    const rect = buttonElement.getBoundingClientRect();
    let flyoutRect = flyoutFrame.getBoundingClientRect();

    if (flyoutRect.width === 0) {
      flyoutRect = { width: 305, height: 420 };
    }

    const buttonCenterX = rect.left + rect.width / 2;
    const flyoutLeft = buttonCenterX - flyoutRect.width / 2;

    const flyoutTop = rect.top - flyoutRect.height - 15;

    flyoutFrame.style.position = "absolute";
    flyoutFrame.style.overflow = "visible";
    flyoutFrame.style.top = `${Math.max(10, flyoutTop)}px`;
    flyoutFrame.style.left = `${Math.max(
      10,
      Math.min(flyoutLeft, window.innerWidth - flyoutRect.width - 10)
    )}px`;

    panel.style.position = "fixed";
    panel.style.top = "0";
    panel.style.left = "0";
    panel.style.width = "100%";
    panel.style.height = "100%";
    panel.style.pointerEvents = "none";

    flyoutFrame.style.pointerEvents = "all";

    log.debug("Flyout frame positioned", {
      top: flyoutFrame.style.top,
      left: flyoutFrame.style.left,
      buttonRect: rect,
      flyoutRect: flyoutRect,
    });
  }

  function updateChromaPreview(chroma, chromaImage) {
    const imagePath = chroma.imagePath;

    if (imagePath) {
      if (imagePath.startsWith("local-preview://")) {
        const pathParts = imagePath.replace("local-preview://", "").split("/");
        if (pathParts.length >= 4) {
          const championId = pathParts[0];
          const skinId = pathParts[1];
          const chromaId = pathParts[2];

          if (bridge) bridge.send({
            type: "request-local-preview",
            championId: parseInt(championId),
            skinId: parseInt(skinId),
            chromaId: parseInt(chromaId),
            timestamp: Date.now(),
          });

          pendingLocalPreviews.set(parseInt(chromaId), { chromaImage, chroma });

          log.debug(
            `[ChromaWheel] Requested local preview for champion ${championId}, skin ${skinId}, chroma ${chromaId}`
          );

          chromaImage.style.background = "";
          chromaImage.style.backgroundImage = "";
          chromaImage.style.display = "none";
        } else {
          chromaImage.style.display = "none";
        }
      } else {
        chromaImage.style.background = "";
        chromaImage.style.backgroundImage = `url('${imagePath}')`;
        chromaImage.style.backgroundSize = "contain";
        chromaImage.style.backgroundPosition = "center";
        chromaImage.style.backgroundRepeat = "no-repeat";
        chromaImage.style.display = "";
      }
    } else {
      chromaImage.style.display = "none";
    }
  }

  function updateChromaButtonColor() {
    const buttons = document.querySelectorAll(BUTTON_SELECTOR);
    log.debug(
      `[ChromaWheel] updateChromaButtonColor: Found ${buttons.length} button(s) to update`
    );
    buttons.forEach((button) => {
      const content = button.querySelector(".content");
      if (!content) {
        log.debug(
          `[ChromaWheel] Button color update: no .content element found`
        );
        return;
      }

      if (
        selectedChromaData &&
        selectedChromaData.buttonIconPath &&
        selectedChromaData.buttonIconPath.startsWith("local-asset://")
      ) {
        const lastAppliedChromaId = content.getAttribute("data-last-chroma-id");
        const chromaIdChanged =
          lastAppliedChromaId !== String(selectedChromaData.id);

        const hasPendingRequestForThisChroma = pendingLocalAssets.has(
          selectedChromaData.id
        );

        if (chromaIdChanged || !hasPendingRequestForThisChroma) {
          const iconPath = selectedChromaData.buttonIconPath.replace(
            "local-asset://",
            ""
          );

          if (bridge) bridge.send({
            type: "request-local-asset",
            assetPath: iconPath,
            chromaId: selectedChromaData.id,
            timestamp: Date.now(),
          });

          pendingLocalAssets.set(selectedChromaData.id, {
            contents: content,
            chroma: selectedChromaData,
          });

          content.setAttribute(
            "data-last-chroma-id",
            String(selectedChromaData.id)
          );

          log.debug(
            `[ChromaWheel] Requested button icon for chroma selection button: ${iconPath} for chroma ${selectedChromaData.id} (chromaIdChanged: ${chromaIdChanged})`
          );

          const existingBgImage = content.style.backgroundImage;
          const hasExistingIcon =
            existingBgImage &&
            existingBgImage !== "none" &&
            existingBgImage !== "";

          if (!hasExistingIcon) {
            content.style.setProperty("background", "", "important");
            content.style.setProperty("background-image", "", "important");
            content.style.setProperty(
              "background-color",
              "#1e2328",
              "important"
            );
            content.style.setProperty(
              "background-size",
              "contain",
              "important"
            );
            content.style.setProperty(
              "background-position",
              "center",
              "important"
            );
            content.style.setProperty(
              "background-repeat",
              "no-repeat",
              "important"
            );
            log.debug(
              `[ChromaWheel] Button icon: using placeholder until Python serves ${iconPath}`
            );
          } else {
            log.debug(
              `[ChromaWheel] Button icon: keeping existing icon visible while new icon loads for chroma ${selectedChromaData.id}`
            );
          }
        } else {
          log.debug(
            `[ChromaWheel] Button icon already loaded and pending for chroma ${selectedChromaData.id}, keeping existing icon`
          );
        }
        return;
      }

      const isElementalistLux =
        selectedChromaData &&
        (selectedChromaData.id === 99007 ||
          (selectedChromaData.id >= 99991 && selectedChromaData.id <= 99999));
      const isDefault =
        !selectedChromaData ||
        (selectedChromaData.name === "Default" && !isElementalistLux) ||
        (!selectedChromaData.primaryColor && !isElementalistLux) ||
        selectedChromaData.id === 0;

      if (isDefault) {
        content.style.setProperty(
          "background",
          "url(/fe/lol-champ-select/images/config/button-chroma.png) no-repeat",
          "important"
        );
        content.style.setProperty("background-size", "contain", "important");
        content.style.setProperty(
          "background-color",
          "transparent",
          "important"
        );
        content.style.setProperty(
          "background-image",
          "url(/fe/lol-champ-select/images/config/button-chroma.png)",
          "important"
        );
        log.debug(`[ChromaWheel] Button color: default (no color)`);
      } else {
        const color = selectedChromaData.primaryColor.startsWith("#")
          ? selectedChromaData.primaryColor
          : `#${selectedChromaData.primaryColor}`;
        content.style.setProperty("background", color, "important");
        content.style.setProperty("background-color", color, "important");
        content.style.setProperty("background-image", "none", "important");
        content.style.setProperty("background-size", "cover", "important");
        log.debug(
          `[ChromaWheel] Button color updated: ${color} (chroma ID: ${selectedChromaData.id}, name: ${selectedChromaData.name})`
        );
      }
    });

    const chromaIcons = document.querySelectorAll(".chroma.icon");
    if (chromaIcons.length > 0) {
      chromaIcons.forEach((chromaIcon) => {
        const isActiveSwiftplay = chromaIcon.closest(
          ".thumbnail-wrapper.active-skin"
        );
        if (isActiveSwiftplay) {
          const isDefault =
            !selectedChromaData ||
            selectedChromaData.name === "Default" ||
            !selectedChromaData.primaryColor ||
            selectedChromaData.id === 0;

          if (isDefault) {
            chromaIcon.classList.remove("selected");
            chromaIcon.style.setProperty(
              "background",
              "url(/fe/lol-static-assets/images/skin-viewer/icon-chroma-default.png) 0 0 no-repeat",
              "important"
            );
            chromaIcon.style.setProperty(
              "background-size",
              "contain",
              "important"
            );
            chromaIcon.style.setProperty("border", "none", "important");
            chromaIcon.style.setProperty("border-radius", "", "important");
            chromaIcon.style.setProperty("box-shadow", "", "important");
            chromaIcon.style.setProperty("height", "", "important");
            chromaIcon.style.setProperty("width", "", "important");
            log.debug(`[ChromaWheel] Swiftplay .chroma.icon: reset to default`);
          } else {
            const color = selectedChromaData.primaryColor.startsWith("#")
              ? selectedChromaData.primaryColor
              : `#${selectedChromaData.primaryColor}`;

            const gradient = `linear-gradient(135deg, ${color} 0%, ${color} 50%, ${color} 50%, ${color} 100%)`;

            chromaIcon.classList.add("selected");
            chromaIcon.style.setProperty("background", gradient, "important");
            chromaIcon.style.setProperty(
              "border",
              "2px solid #c89b3c",
              "important"
            );
            chromaIcon.style.setProperty("border-radius", "100%", "important");
            chromaIcon.style.setProperty(
              "box-shadow",
              "inset 0 0 4px 4px rgba(0,0,0,.75), inset 0 0 2px 2px rgba(1,10,19,.75)",
              "important"
            );
            chromaIcon.style.setProperty("height", "23px", "important");
            chromaIcon.style.setProperty("width", "23px", "important");

            log.debug(
              `[ChromaWheel] Swiftplay .chroma.icon updated: ${color} (chroma ID: ${selectedChromaData.id})`
            );
          }
        }
      });
    }

    if (buttons.length > 0) {
      const firstButton = buttons[0];
      const isSwiftplay = firstButton.closest(".thumbnail-wrapper.active-skin");
      log.debug(
        `[ChromaWheel] Updated ${buttons.length} button(s) ${isSwiftplay ? "(Swiftplay mode)" : "(normal champ select)"
        }`
      );
    }
  }

  function selectChroma(
    chroma,
    allChromas,
    chromaImage,
    clickedButton,
    scrollable
  ) {
    log.info(
      `[ChromaWheel] selectChroma called for: ${chroma.name} (ID: ${chroma.id})`
    );

    allChromas.forEach((c) => {
      c.selected = c.id === chroma.id;
    });

    scrollable.querySelectorAll(".chroma-skin-button").forEach((btn) => {
      btn.classList.remove("selected");
    });
    clickedButton.classList.add("selected");

    updateChromaPreview(chroma, chromaImage);

    selectedChromaData = {
      id: chroma.id,
      primaryColor:
        chroma.primaryColor || chroma.colors?.[1] || chroma.colors?.[0] || null,
      colors: chroma.colors || [],
      name: chroma.name,
      buttonIconPath: chroma.buttonIconPath || null,
    };

    updateChromaButtonColor();

    const championId = skinMonitorState?.championId || null;
    const baseSkinId = skinMonitorState?.skinId || null;
    log.info(
      `[ChromaWheel] Sending chroma selection to Python: ID=${chroma.id}, championId=${championId}, baseSkinId=${baseSkinId}`
    );
    if (bridge) bridge.send({
      type: "chroma-selection",
      skinId: chroma.id,
      chromaId: chroma.id,
      chromaName: chroma.name,
      championId: championId,
      baseSkinId: baseSkinId,
      primaryColor: selectedChromaData.primaryColor,
      timestamp: Date.now(),
    });

    if (window.fetch) {
      fetch("/lol-champ-select/v1/session/my-selection", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          selectedSkinId: chroma.id,
        }),
      })
        .then(() => {
          log.debug(`Successfully set chroma: ${chroma.id}`);
        })
        .catch((err) => {
          log.warn(`Failed to set chroma: ${chroma.id}`, err);
        });
    } else {
      log.debug(`Selected chroma: ${chroma.id} (API call not available)`);
    }

    const panel = document.getElementById(PANEL_ID);
    if (panel) {
      log.info("[ChromaWheel] Closing panel after chroma selection");
      panel.remove();
    }
  }

  function toggleChromaPanel(buttonElement, skinItem) {
    log.info("[ChromaWheel] toggleChromaPanel called");

    const currentSkinId = skinMonitorState?.skinId ?? null;
    if (currentSkinId && HOL_SKIN_IDS.has(currentSkinId)) {
      log.debug(`[ChromaWheel] Skipping panel for HOL skin ${currentSkinId} (handled by FormsWheel)`);
      return;
    }

    if (!buttonElement) {
      log.warn(
        "[ChromaWheel] Cannot open panel: chroma button element not provided"
      );
      return;
    }

    const buttonVisible =
      buttonElement.offsetParent !== null &&
      buttonElement.style.display !== "none" &&
      buttonElement.style.opacity !== "0";
    const hasChromas =
      skinMonitorState?.hasChromas ||
      buttonElement._luLastVisibilityState === true;

    if (!buttonVisible || !hasChromas) {
      log.warn(
        "[ChromaWheel] Cannot open panel: chroma button not visible or no chromas"
      );
      return;
    }

    const existingPanel = document.getElementById(PANEL_ID);
    if (existingPanel) {
      log.info("[ChromaWheel] Closing existing panel");
      existingPanel.remove();
      return;
    }

    log.info("[ChromaWheel] Opening chroma panel...");
    log.debug("Extracting skin data...");
    let skinData = getCachedSkinData(skinItem);

    if (!skinData || !extractSkinIdFromData(skinData)) {
      log.info(
        "[ChromaWheel] Could not extract skin data from DOM, using skin state data"
      );
      if (skinMonitorState && skinMonitorState.skinId) {
        skinData = {
          id: skinMonitorState.skinId,
          skinId: skinMonitorState.skinId,
          championId: skinMonitorState.championId,
          name: skinMonitorState.name,
        };
        log.info("[ChromaWheel] Using skin state data:", {
          skinId: skinData.skinId,
          championId: skinData.championId,
          name: skinData.name,
        });
      } else {
        log.warn(
          "[ChromaWheel] Could not extract skin data from skin item and no skin state available",
          skinItem
        );
        const fallbackData = {
          name: "Champion",
          skinId: 0,
          championId: 0,
        };
        const fallbackChromas = [
          {
            id: 0,
            name: "Default",
            imagePath: "",
            selected: true,
            locked: false,
          },
        ];
        createChromaPanel(fallbackData, fallbackChromas, buttonElement);
        return;
      }
    } else {
      log.info("[ChromaWheel] Skin data extracted from DOM:", {
        skinId: extractSkinIdFromData(skinData),
        championId: skinData?.championId,
        name: skinData?.name,
      });
    }

    log.info("[ChromaWheel] Getting chroma data...");

    const championId = getChampionIdFromContext(
      skinData,
      extractSkinIdFromData(skinData),
      skinItem
    );
    log.info(
      `[ChromaWheel] Champion ID: ${championId}, Cache has data: ${championId ? championSkinCache.has(championId) : "N/A"
      }`
    );
    if (championId) {
      const fetchInProgress = pendingChampionRequests.has(championId);

      if (!championSkinCache.has(championId)) {
        if (fetchInProgress) {
          log.debug(
            `Champion ${championId} data fetch already in progress, waiting...`
          );
          pendingChampionRequests
            .get(championId)
            .then(() => {
              const chromas = getChromaData(skinData);
              log.debug("Chromas found after waiting for fetch:", chromas);
              if (chromas.length === 0) {
                log.warn(
                  "No chromas found after fetch completed, using fallback"
                );
                const defaultChromas = [
                  {
                    id: skinData.skinId || skinData.id || 0,
                    name: "Default",
                    imagePath: "",
                    selected: true,
                    locked: false,
                  },
                ];
                createChromaPanel(skinData, defaultChromas, buttonElement);
                return;
              }
              createChromaPanel(skinData, chromas, buttonElement);
            })
            .catch((err) => {
              log.warn(
                "Failed while waiting for champion data, using available chromas",
                err
              );
              const chromas = getChromaData(skinData);
              if (chromas.length === 0) {
                const defaultChromas = [
                  {
                    id: skinData.skinId || skinData.id || 0,
                    name: "Default",
                    imagePath: "",
                    selected: true,
                    locked: false,
                  },
                ];
                createChromaPanel(skinData, defaultChromas, buttonElement);
              } else {
                createChromaPanel(skinData, chromas, buttonElement);
              }
            });
          return;
        }

        log.debug(`Champion ${championId} data not cached, fetching...`);
        fetchChampionSkinData(championId)
          .then(() => {
            const chromas = getChromaData(skinData);
            log.debug("Chromas found after fetch:", chromas);
            if (chromas.length === 0) {
              log.warn(
                "No chromas found for this skin after fetch, creating with default"
              );
              const defaultChromas = [
                {
                  id: skinData.skinId || skinData.id || 0,
                  name: "Default",
                  imagePath: "",
                  selected: true,
                  locked: false,
                },
              ];
              createChromaPanel(skinData, defaultChromas, buttonElement);
              return;
            }
            log.debug("Creating chroma panel with fetched chromas...");
            createChromaPanel(skinData, chromas, buttonElement);
            log.info("Chroma panel opened successfully");
          })
          .catch((err) => {
            log.warn(
              "Failed to fetch champion data, using available chromas",
              err
            );
            const chromas = getChromaData(skinData);
            if (chromas.length === 0) {
              const defaultChromas = [
                {
                  id: skinData.skinId || skinData.id || 0,
                  name: "Default",
                  imagePath: "",
                  selected: true,
                  locked: false,
                },
              ];
              createChromaPanel(skinData, defaultChromas, buttonElement);
            } else {
              createChromaPanel(skinData, chromas, buttonElement);
            }
          });
        return;
      }
    }

    const chromas = getChromaData(skinData);
    log.info(`[ChromaWheel] Chromas found: ${chromas.length} total`);
    log.info(
      "[ChromaWheel] Chroma details:",
      chromas.map((c) => ({
        id: c.id,
        name: c.name,
        hasColor: !!c.primaryColor,
        color: c.primaryColor,
        hasImage: !!c.imagePath,
        locked: c.locked,
      }))
    );

    if (chromas.length === 0) {
      log.warn(
        "[ChromaWheel] No chromas found for this skin, creating with default"
      );
      const defaultChromas = [
        {
          id: skinData.skinId || skinData.id || 0,
          name: "Default",
          imagePath: "",
          selected: true,
          locked: false,
        },
      ];
      createChromaPanel(skinData, defaultChromas, buttonElement);
      return;
    }

    log.info(
      `[ChromaWheel] Creating chroma panel with ${chromas.length} chromas...`
    );
    createChromaPanel(skinData, chromas, buttonElement);
    log.info(
      `[ChromaWheel] Chroma panel opened successfully with ${chromas.length} chroma buttons`
    );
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

  function setupObserver() {
    const requestScan = spaced(scanSkinSelection);
    const observer = new MutationObserver(requestScan);

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class"],
    });

    const intervalId = setInterval(scanSkinSelection, 500);

    return () => {
      observer.disconnect();
      requestScan.cancel();
      clearInterval(intervalId);
    };
  }

  let observerCleanup = null;

  function startObserver() {
    if (observerCleanup) return;
    observerCleanup = setupObserver();
  }

  function stopObserver() {
    if (!observerCleanup) return;
    try {
      observerCleanup();
    } catch (e) {
      log.debug("Observer cleanup failed", e);
    }
    observerCleanup = null;
  }

  function subscribeToSkinMonitor() {
    if (typeof window === "undefined") {
      return;
    }

    if (window.__daliaSkinState) {
      skinMonitorState = window.__daliaSkinState;
      maybeInferChampionLockedFromSkinState(skinMonitorState);

      if (
        skinMonitorState &&
        skinMonitorState.championId &&
        skinMonitorState.skinId
      ) {
        const championId = skinMonitorState.championId;
        if (!championSkinCache.has(championId)) {
          log.info(
            `[ChromaWheel] Warming champion ${championId} data for initial skin ${skinMonitorState.skinId}`
          );
          fetchChampionSkinData(championId)
            .then(() => {
              log.info(
                `[ChromaWheel] Successfully warmed champion ${championId} data (initial)`
              );
              try {
                scanSkinSelection();
              } catch (e) {
                log.debug("Initial scan after champion warmup failed", e);
              }
            })
            .catch((err) => {
              log.warn(
                `[ChromaWheel] Failed to warm champion ${championId} data (initial)`,
                err
              );
            });
        } else {
          log.info(
            `[ChromaWheel] Champion ${championId} data already cached (initial), skipping fetch`
          );
        }
      }
    }

    try {
      scanSkinSelection();
    } catch (e) {
      log.debug("Initial scan after skin state preload failed", e);
    }

    window.addEventListener("lu-skin-monitor-state", (event) => {
      const detail = event?.detail;
      emitBridgeLog("skin_state_update", detail || {});
      const prevState = skinMonitorState;
      skinMonitorState = detail || null;
      maybeInferChampionLockedFromSkinState(skinMonitorState);

      const reportedSkinId = Number(detail?.skinId);
      const selectedChromaId =
        pythonChromaState?.selectedChromaId ?? selectedChromaData?.id ?? null;
      const isSelectedChromaTransition =
        Number.isFinite(reportedSkinId) &&
        selectedChromaId !== null &&
        Number.isFinite(Number(selectedChromaId)) &&
        Number(selectedChromaId) === reportedSkinId;

      if (
        prevState &&
        prevState.skinId !== detail?.skinId &&
        !isSelectedChromaTransition
      ) {
        selectedChromaData = null;
        updateChromaButtonColor();
      }

      if (detail && detail.championId && detail.skinId) {
        const championId = detail.championId;
        const skinId = detail.skinId;

        const shouldFetch = !championSkinCache.has(championId);

        if (shouldFetch) {
          log.info(
            `[ChromaWheel] Warming champion ${championId} data for skin ${skinId}`
          );
          fetchChampionSkinData(championId)
            .then(() => {
              log.info(
                `[ChromaWheel] Successfully warmed champion ${championId} data`
              );
              try {
                scanSkinSelection();
              } catch (e) {
                log.debug("scanSkinSelection failed after champion fetch", e);
              }
            })
            .catch((err) => {
              log.warn(
                `[ChromaWheel] Failed to warm champion ${championId} data`,
                err
              );
            });
        } else {
          log.info(
            `[ChromaWheel] Champion ${championId} data already cached, skipping warmup`
          );
        }
      }

      try {
        scanSkinSelection();
      } catch (e) {
        log.debug("scanSkinSelection failed after state update", e);
      }
    });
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
      bridge = await waitForBridge();

      bridge.subscribe("chroma-state", handleChromaStateUpdate);
      bridge.subscribe("local-preview-url", handleLocalPreviewUrl);
      bridge.subscribe("local-asset-url", handleLocalAssetUrl);
      bridge.subscribe("champion-locked", handleChampionLocked);
      bridge.subscribe("phase-change", handlePhaseChangeFromPython);

      subscribeToSkinMonitor();
      injectCSS();
      scanSkinSelection();
      startObserver();
      log.info("fake chroma button creation active");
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
  } else if (document.readyState === "loading") {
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
