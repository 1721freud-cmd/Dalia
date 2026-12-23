(function createFormsWheel() {
  const LOG_PREFIX = "[FormsWheel]";
  console.log(`${LOG_PREFIX} JS Loaded`);
  const BUTTON_CLASS = "forms-wheel-button";
  const BUTTON_SELECTOR = `.${BUTTON_CLASS}`;
  const PANEL_CLASS = "forms-wheel-panel";
  const PANEL_ID = "forms-wheel-panel-container";
  const SKIN_SELECTORS = [
    ".skin-name-text",
    ".skin-name",
  ];
  const SUPPORTED_SKINS = new Map([
    [
      82054,
      {
        buttonFolder: "uzal_buttons",
        formIds: [82054, 82998, 82999],
        formNames: ["Default", "Form 1", "Form 2"],
        championId: 82,
      },
    ],
    [
      25080,
      {
        buttonFolder: "sbmorg_buttons",
        formIds: [25080, 25999],
        formNames: ["Default", "Form 1"],
        championId: 25,
      },
    ],
    [
      875066,
      {
        buttonFolder: "radiantsett_buttons",
        formIds: [875066, 875998, 875999],
        formNames: ["Default", "Form 2", "Form 3"],
        championId: 875,
      },
    ],
    [
      147001,
      {
        buttonFolder: "kdasera_buttons",
        formIds: [147001, 147002, 147003],
        formNames: ["Default", "Form 1", "Form 2"],
        championId: 147,
      },
    ],
    [
      37006,
      {
        buttonFolder: "djsona_buttons",
        formIds: [37006, 37998, 37999],
        formNames: ["Default", "Form 1", "Form 2"],
        championId: 37,
      },
    ],
    [
      222060,
      {
        buttonFolder: "arcanejinx_buttons",
        formIds: [222060, 222998, 222999],
        formNames: ["Default", "Form 1", "Form 2"],
        championId: 222,
      },
    ],
    [
      145070,
      {
        buttonFolder: "uzikaisa_buttons",
        formIds: [145070, 145071, 145999],
        formNames: ["Default", "Form 1", "Form 2"],
        championId: 145,
      },
    ],
    [
      234043,
      {
        buttonFolder: "rrviego_buttons",
        formIds: [234043, 234994, 234995, 234996, 234997, 234998, 234999],
        formNames: ["Default", "Form 2", "Form 3", "Form 4", "Form 5", "Form 6", "Form 7"],
        championId: 234,
      },
    ],
    [
      21016,
      {
        buttonFolder: "ggmf_buttons",
        formIds: [21016, 21997, 21998, 21999],
        formNames: ["Scarlet Fair", "Zero Hour", "Royal Arms", "Starswarm"],
        championId: 21,
      },
    ],
  ]);

  function escapeHtml(str) {
    if (typeof str !== 'string') return String(str);
    return str
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function isSupportedSkin(skinId) {
    if (!skinId) return false;
    if (SUPPORTED_SKINS.has(skinId)) return true;
    for (const config of SUPPORTED_SKINS.values()) {
      if (config.formIds.includes(skinId)) return true;
    }
    if (
      SPECIAL_BASE_SKIN_IDS.has(skinId) ||
      SPECIAL_CHROMA_SKIN_IDS.has(skinId)
    ) {
      if (
        skinId === 103085 ||
        skinId === 103086 ||
        skinId === 103087
      ) {
        return true;
      }
    }
    return false;
  }

  function getSkinConfig(skinId) {
    if (!skinId) return null;
    if (SUPPORTED_SKINS.has(skinId)) return SUPPORTED_SKINS.get(skinId);
    for (const [baseSkinId, config] of SUPPORTED_SKINS.entries()) {
      if (config.formIds.includes(skinId)) return config;
    }
    return null;
  }

  function getBaseSkinId(skinId) {
    if (!skinId) return null;
    if (SUPPORTED_SKINS.has(skinId)) return skinId;
    for (const [baseSkinId, config] of SUPPORTED_SKINS.entries()) {
      if (config.formIds.includes(skinId)) return baseSkinId;
    }
    return null;
  }

  const SPECIAL_BASE_SKIN_IDS = new Set([99007, 25080, 103085]);
  const SPECIAL_CHROMA_SKIN_IDS = new Set([100001, 103086, 103087, 88888]);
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

  const HOVER_BUTTON_ASSET = "hol-button.png";
  const HOVER_BUTTON_HOVER_ASSET = "hol-button-hover.png";
  let hoverButtonNormalUrl = null;
  let hoverButtonHoverUrl = null;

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
          console.debug("[FormsWheel] Failed to play chroma click sound:", err);
        }
      });
    } catch (err) {
      if (window?.console) {
        console.debug(
          "[FormsWheel] Error initializing chroma click sound:",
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
      height: 36px;
      left: 50%;
      position: absolute;
      transform: translateX(-50%) translateY(50%);
      width: 36px;
      z-index: 1000 !important;
      background-size: contain;
      background-position: center;
      background-repeat: no-repeat;
      transition: opacity 0.2s, background-color 0.2s;
      border: none !important;
      border-radius: 0 !important;
    }

    .${BUTTON_CLASS}[data-hidden],
    .${BUTTON_CLASS}[data-hidden] * {
      pointer-events: none !important;
      cursor: default !important;
      visibility: hidden !important;
    }

    .${BUTTON_CLASS} .outer-mask,
    .${BUTTON_CLASS} .frame-color,
    .${BUTTON_CLASS} .content,
    .${BUTTON_CLASS} .inner-mask {
      display: none !important;
    }

    .thumbnail-wrapper.active-skin {
      position: relative;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} {
      direction: ltr;
      background: transparent;
      cursor: pointer;
      height: 36px;
      width: 36px;
      bottom: 1px;
      left: 50%;
      position: absolute;
      transform: translateX(-50%) translateY(50%);
      z-index: 10;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} .outer-mask {
      display: block !important;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} .frame-color,
    .thumbnail-wrapper .${BUTTON_CLASS} .content {
      display: block !important;
    }

    .thumbnail-wrapper .${BUTTON_CLASS} .content {
      transform: translate(1px, 1px);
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
      const payload = {
        type: "chroma-log",
        source: "FormsWheel",
        event,
        level,
        data,
        timestamp: Date.now(),
      };
      if (bridge) bridge.send(payload);
    } catch (error) {
      console.debug(`${LOG_PREFIX} Failed to emit bridge log`, error);
    }
  }

  const pendingLocalPreviews = new Map();
  const pendingLocalAssets = new Map();

  function handleLocalPreviewUrl(data) {
    const { championId, skinId, chromaId, url } = data;
    log.debug(
      `[FormsWheel] Received local preview URL: ${url} for chroma ${chromaId}`
    );

    const pending = pendingLocalPreviews.get(chromaId);
    if (pending && pending.chromaImage) {
      pending.chromaImage.style.background = "";
      pending.chromaImage.style.backgroundImage = `url('${url}')`;
      pending.chromaImage.style.backgroundSize = "contain";
      pending.chromaImage.style.backgroundPosition = "center";
      pending.chromaImage.style.backgroundRepeat = "no-repeat";
      pending.chromaImage.style.display = "";
      log.debug(`[FormsWheel] Applied local preview URL to chroma image`);
    }

    pendingLocalPreviews.delete(chromaId);
  }

  function handleLocalAssetUrl(data) {
    let { assetPath, chromaId, url } = data;
    if (url && typeof url === 'string') {
      url = url.replace('localhost', '127.0.0.1');
    }
    log.debug(
      `[FormsWheel] Received local asset URL: ${url} for chroma ${chromaId || "N/A"
      }`
    );

    if (assetPath === HOVER_BUTTON_ASSET && url) {
      hoverButtonNormalUrl = url;
      log.info(`[FormsWheel] Received hover button normal asset URL: ${url}`);
      const buttons = document.querySelectorAll(BUTTON_SELECTOR);
      log.info(
        `[FormsWheel] Updating ${buttons.length} existing buttons with asset URL`
      );
      buttons.forEach((btn) => {
        updateHoverButtonImage(btn);
      });
      return;
    } else if (assetPath === HOVER_BUTTON_HOVER_ASSET && url) {
      hoverButtonHoverUrl = url;
      log.info(`[FormsWheel] Received hover button hover asset URL: ${url}`);
      return;
    }

    if (assetPath === ARAM_BACKGROUND_ASSET_PATH && url) {
      aramBackgroundImageUrl = url;
      aramBackgroundRequestPending = false;

      if (currentChromaInfoElement) {
        currentChromaInfoElement.style.backgroundImage = `url('${url}')`;
        log.debug("[FormsWheel] Applied ARAM background image to chroma panel");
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
        `[FormsWheel] Applied local asset URL to button icon for chroma ${chromaId}`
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
      `[FormsWheel] Received chroma state from Python: selectedChromaId=${data.selectedChromaId}, chromaColor=${data.chromaColor}`
    );

    const isElementalistLux = (id) => {
      return id === 99007 || (id >= 99991 && id <= 99999);
    };

    const isMordekaiser = (id) => {
      return id === 82054 || id === 82998 || id === 82999;
    };

    const isMorgana = (id) => {
      return id === 25080 || id === 25999;
    };

    const isHolChroma = (id) => {
      return id === 103085 || id === 103086 || id === 103087;
    };

    const getButtonIconPathForElementalist = (chromaId) => {
      if (isElementalistLux(chromaId)) {
        return getElementalistButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForMordekaiser = (chromaId) => {
      if (isMordekaiser(chromaId)) {
        return getMordekaiserButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForMorgana = (chromaId) => {
      if (isMorgana(chromaId)) {
        return getMorganaButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForSett = (chromaId) => {
      if (isSett(chromaId)) {
        return getSettButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForSeraphine = (chromaId) => {
      if (isSeraphine(chromaId)) {
        return getSeraphineButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForSona = (chromaId) => {
      if (isSona(chromaId)) {
        return getSonaButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForJinx = (chromaId) => {
      if (isJinx(chromaId)) {
        return getJinxButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForKaisa = (chromaId) => {
      if (isKaisa(chromaId)) {
        return getKaisaButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForViego = (chromaId) => {
      if (isViego(chromaId)) {
        return getViegoButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForMissFortune = (chromaId) => {
      if (isMissFortune(chromaId)) {
        return getMissFortuneButtonIconPath(chromaId);
      }
      return null;
    };

    const getButtonIconPathForHol = (chromaId) => {
      if (isHolChroma(chromaId)) {
        let baseSkinId;
        let championId;

        if (chromaId === 103085 || chromaId === 103086 || chromaId === 103087) {
          baseSkinId = 103085;
          championId = 103;
        } else {
          return null;
        }

        return getHolButtonIconPath(championId, chromaId, baseSkinId);
      }
      return null;
    };

    if (data.selectedChromaId && data.chromaColor) {
      const buttonIconPath =
        getButtonIconPathForElementalist(data.selectedChromaId) ||
        getButtonIconPathForMordekaiser(data.selectedChromaId) ||
        getButtonIconPathForMorgana(data.selectedChromaId) ||
        getButtonIconPathForSett(data.selectedChromaId) ||
        getButtonIconPathForSeraphine(data.selectedChromaId) ||
        getButtonIconPathForSona(data.selectedChromaId) ||
        getButtonIconPathForJinx(data.selectedChromaId) ||
        getButtonIconPathForKaisa(data.selectedChromaId) ||
        getButtonIconPathForViego(data.selectedChromaId) ||
        getButtonIconPathForMissFortune(data.selectedChromaId) ||
        getButtonIconPathForHol(data.selectedChromaId) ||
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
          `[FormsWheel] Found base skin ID ${baseSkinId} for chroma ${data.currentSkinId} from chromaParentMap`
        );
      }

      if (!baseSkinId && chromaParentMap.has(data.selectedChromaId)) {
        baseSkinId = chromaParentMap.get(data.selectedChromaId);
        log.debug(
          `[FormsWheel] Found base skin ID ${baseSkinId} for selected chroma ${data.selectedChromaId} from chromaParentMap`
        );
      }

      if (isElementalistLux(data.selectedChromaId)) {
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
          `[FormsWheel] Elementalist Lux form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isMorgana(data.selectedChromaId)) {
        const baseFormId = 25080;
        const morganaChampionId = 25;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getMorganaButtonIconPath(baseFormId),
          };
        } else {
          const forms = getMorganaForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getMorganaButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getMorganaButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Spirit Blossom Morgana form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isSett(data.selectedChromaId)) {
        const baseFormId = 875066;
        const settChampionId = 875;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getSettButtonIconPath(baseFormId),
          };
        } else {
          const forms = getSettForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getSettButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getSettButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Radiant Sett form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isSeraphine(data.selectedChromaId)) {
        const baseFormId = 147001;
        const seraphineChampionId = 147;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getSeraphineButtonIconPath(baseFormId),
          };
        } else {
          const forms = getSeraphineForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getSeraphineButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getSeraphineButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] KDA Seraphine form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isSona(data.selectedChromaId)) {
        const baseFormId = 37006;
        const sonaChampionId = 37;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getSonaButtonIconPath(baseFormId),
          };
        } else {
          const forms = getSonaForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getSonaButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getSonaButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] DJ Sona form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isJinx(data.selectedChromaId)) {
        const baseFormId = 222060;
        const jinxChampionId = 222;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getJinxButtonIconPath(baseFormId),
          };
        } else {
          const forms = getJinxForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getJinxButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getJinxButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Arcane Fractured Jinx form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isKaisa(data.selectedChromaId)) {
        const baseFormId = 145070;
        const kaisaChampionId = 145;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getKaisaButtonIconPath(baseFormId),
          };
        } else {
          const forms = getKaisaForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getKaisaButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getKaisaButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Uzi Kaisa form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isViego(data.selectedChromaId)) {
        const baseFormId = 234043;
        const viegoChampionId = 234;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getViegoButtonIconPath(baseFormId),
          };
        } else {
          const forms = getViegoForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getViegoButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getViegoButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Viego form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isMissFortune(data.selectedChromaId)) {
        const baseFormId = 21016;
        const missFortuneChampionId = 21;

        if (data.selectedChromaId === baseFormId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Scarlet Fair",
            buttonIconPath: getMissFortuneButtonIconPath(baseFormId),
          };
        } else {
          const forms = getMissFortuneForms();
          const form = forms.find((f) => f.id === data.selectedChromaId);
          if (form) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: form.name || "Selected",
              buttonIconPath: getMissFortuneButtonIconPath(form.id),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getMissFortuneButtonIconPath(data.selectedChromaId),
            };
          }
        }
        log.debug(
          `[FormsWheel] Gun Goddess Miss Fortune form detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
        );
      } else if (isHolChroma(data.selectedChromaId)) {
        let baseSkinId;
        let championId;

        if (
          data.selectedChromaId === 103085 ||
          data.selectedChromaId === 103086 ||
          data.selectedChromaId === 103087
        ) {
          baseSkinId = 103085;
          championId = 103;
        } else {
          return;
        }

        if (data.selectedChromaId === baseSkinId) {
          selectedChromaData = {
            id: data.selectedChromaId,
            primaryColor: null,
            colors: [],
            name: "Default",
            buttonIconPath: getHolButtonIconPath(
              championId,
              baseSkinId,
              baseSkinId
            ),
          };
        } else {
          const holChromas = getAhriHolChromas();
          const holChroma = holChromas.find(
            (c) => c.id === data.selectedChromaId
          );
          if (holChroma) {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: holChroma.name || "Selected",
              buttonIconPath: getHolButtonIconPath(
                championId,
                data.selectedChromaId,
                baseSkinId
              ),
            };
          } else {
            selectedChromaData = {
              id: data.selectedChromaId,
              primaryColor: null,
              colors: [],
              name: "Selected",
              buttonIconPath: getHolButtonIconPath(
                championId,
                data.selectedChromaId,
                baseSkinId
              ),
            };
          }
        }
        log.debug(
          `[FormsWheel] HOL chroma detected: ${data.selectedChromaId}, buttonIconPath: ${selectedChromaData.buttonIconPath}`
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
            `[FormsWheel] Looking for chroma ${data.selectedChromaId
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
            `[FormsWheel] Found chroma color from cache: ${foundChroma.primaryColor}`
          );
        } else {
          if (
            selectedChromaData &&
            selectedChromaData.id === data.selectedChromaId
          ) {
            log.debug(
              `[FormsWheel] Keeping existing selectedChromaData for chroma ${data.selectedChromaId}`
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
              `[FormsWheel] Could not find chroma color for ${data.selectedChromaId}, using default`
            );
          }
        }
      }
    } else {
      let buttonIconPath = null;
      if (isElementalistLux(data.currentSkinId)) {
        buttonIconPath = getElementalistButtonIconPath(data.currentSkinId);
      } else if (isMorgana(data.currentSkinId)) {
        buttonIconPath = getMorganaButtonIconPath(data.currentSkinId);
      } else if (isSett(data.currentSkinId)) {
        buttonIconPath = getSettButtonIconPath(data.currentSkinId);
      } else if (isSeraphine(data.currentSkinId)) {
        buttonIconPath = getSeraphineButtonIconPath(data.currentSkinId);
      } else if (isSona(data.currentSkinId)) {
        buttonIconPath = getSonaButtonIconPath(data.currentSkinId);
      } else if (isJinx(data.currentSkinId)) {
        buttonIconPath = getJinxButtonIconPath(data.currentSkinId);
      } else if (isKaisa(data.currentSkinId)) {
        buttonIconPath = getKaisaButtonIconPath(data.currentSkinId);
      } else if (isViego(data.currentSkinId)) {
        buttonIconPath = getViegoButtonIconPath(data.currentSkinId);
      } else if (isMissFortune(data.currentSkinId)) {
        buttonIconPath = getMissFortuneButtonIconPath(data.currentSkinId);
      } else if (isHolChroma(data.currentSkinId)) {
        let baseSkinId;
        let championId;

        if (
          data.currentSkinId === 103085 ||
          data.currentSkinId === 103086 ||
          data.currentSkinId === 103087
        ) {
          baseSkinId = 103085;
          championId = 103;
        }

        if (baseSkinId && championId) {
          buttonIconPath = getHolButtonIconPath(
            championId,
            data.currentSkinId,
            baseSkinId
          );
        }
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

    log.debug("[FormsWheel] Requesting ARAM background image from Python", {
      assetPath: ARAM_BACKGROUND_ASSET_PATH,
    });

    if (bridge) {
      bridge.send(payload);
    } else {
      aramBackgroundRequestPending = false;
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

  function getKaisaForms() {
    const forms = [
      {
        id: 145071,
        name: "Form 1",
        colors: [],
        form_path: "Kaisa/Forms/Uzi Kaisa Form 1.zip",
      },
      {
        id: 145999,
        name: "Form 2",
        colors: [],
        form_path: "Kaisa/Forms/Uzi Kaisa Form 2.zip",
      },
    ];
    log.debug(
      `[getKaisaForms] Created ${forms.length} Uzi Kaisa Forms with real IDs (145071, 145999)`
    );
    return forms;
  }

  function getViegoForms() {
    const forms = [
      {
        id: 234994,
        name: "Form 2",
        colors: [],
        form_path: "Viego/Forms/Viego Form 2.zip",
      },
      {
        id: 234995,
        name: "Form 3",
        colors: [],
        form_path: "Viego/Forms/Viego Form 3.zip",
      },
      {
        id: 234996,
        name: "Form 4",
        colors: [],
        form_path: "Viego/Forms/Viego Form 4.zip",
      },
      {
        id: 234997,
        name: "Form 5",
        colors: [],
        form_path: "Viego/Forms/Viego Form 5.zip",
      },
      {
        id: 234998,
        name: "Form 6",
        colors: [],
        form_path: "Viego/Forms/Viego Form 6.zip",
      },
      {
        id: 234999,
        name: "Form 7",
        colors: [],
        form_path: "Viego/Forms/Viego Form 7.zip",
      },
    ];
    log.debug(
      `[getViegoForms] Created ${forms.length} Viego Forms with real IDs (234994-234999)`
    );
    return forms;
  }

  function getAhriHolChromas() {
    const chromas = [
      { id: 103086, skinId: 103085, name: "Immortalized Legend", colors: [] },
      { id: 103087, skinId: 103085, name: "Form 2", colors: [] },
    ];
    log.debug(
      `[getAhriHolChromas] Created ${chromas.length} Risen Legend Ahri HOL chromas with real skin IDs (103086, 103087)`
    );
    return chromas;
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

  function getSettForms() {
    const forms = [
      {
        id: 875998,
        name: "Form 2",
        colors: [],
        form_path: "Sett/Forms/Radiant Sett Form 2.zip",
      },
      {
        id: 875999,
        name: "Form 3",
        colors: [],
        form_path: "Sett/Forms/Radiant Sett Form 3.zip",
      },
    ];
    log.debug(
      `[getSettForms] Created ${forms.length} Radiant Sett Forms with real IDs (875998, 875999)`
    );
    return forms;
  }

  function getSeraphineForms() {
    const forms = [
      {
        id: 147002,
        name: "Form 1",
        colors: [],
        form_path: "Seraphine/Forms/KDA Seraphine Form 1.zip",
      },
      {
        id: 147003,
        name: "Form 2",
        colors: [],
        form_path: "Seraphine/Forms/KDA Seraphine Form 2.zip",
      },
    ];
    log.debug(
      `[getSeraphineForms] Created ${forms.length} KDA Seraphine Forms with real IDs (147002, 147003)`
    );
    return forms;
  }

  function getSonaForms() {
    const forms = [
      {
        id: 37998,
        name: "Form 1",
        colors: [],
        form_path: "Sona/Forms/DJ Sona Form 1.zip",
      },
      {
        id: 37999,
        name: "Form 2",
        colors: [],
        form_path: "Sona/Forms/DJ Sona Form 2.zip",
      },
    ];
    log.debug(
      `[getSonaForms] Created ${forms.length} DJ Sona Forms with real IDs (37998, 37999)`
    );
    return forms;
  }

  function getJinxForms() {
    const forms = [
      {
        id: 222998,
        name: "Form 1",
        colors: [],
        form_path: "Jinx/Forms/Arcane Fractured Jinx Form 1.zip",
      },
      {
        id: 222999,
        name: "Form 2",
        colors: [],
        form_path: "Jinx/Forms/Arcane Fractured Jinx Form 2.zip",
      },
    ];
    log.debug(
      `[getJinxForms] Created ${forms.length} Arcane Fractured Jinx Forms with real IDs (222998, 222999)`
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
    let buttonNumber;
    if (formId === 25080) {
      buttonNumber = 1;
    } else if (formId === 25999) {
      buttonNumber = 2;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://sbmorg_buttons/${buttonNumber}.png`;
    return path;
  }

  function getSettButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 875066) {
      buttonNumber = 1;
    } else if (formId === 875998) {
      buttonNumber = 2;
    } else if (formId === 875999) {
      buttonNumber = 3;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://radiantsett_buttons/${buttonNumber}.png`;
    return path;
  }

  function getSeraphineButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 147001) {
      buttonNumber = 1;
    } else if (formId === 147002) {
      buttonNumber = 2;
    } else if (formId === 147003) {
      buttonNumber = 3;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://kdasera_buttons/${buttonNumber}.png`;
    return path;
  }

  function getSonaButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 37006) {
      buttonNumber = 1;
    } else if (formId === 37998) {
      buttonNumber = 2;
    } else if (formId === 37999) {
      buttonNumber = 3;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://djsona_buttons/${buttonNumber}.png`;
    return path;
  }

  function getJinxButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 222060) {
      buttonNumber = 1;
    } else if (formId === 222998) {
      buttonNumber = 2;
    } else if (formId === 222999) {
      buttonNumber = 3;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://arcanejinx_buttons/${buttonNumber}.png`;
    return path;
  }

  function getKaisaButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 145070) {
      buttonNumber = 1;
    } else if (formId === 145071) {
      buttonNumber = 2;
    } else if (formId === 145999) {
      buttonNumber = 3;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://uzikaisa_buttons/${buttonNumber}.png`;
    return path;
  }

  function getViegoButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 234043) {
      buttonNumber = 1;
    } else if (formId === 234994) {
      buttonNumber = 2;
    } else if (formId === 234995) {
      buttonNumber = 3;
    } else if (formId === 234996) {
      buttonNumber = 4;
    } else if (formId === 234997) {
      buttonNumber = 5;
    } else if (formId === 234998) {
      buttonNumber = 6;
    } else if (formId === 234999) {
      buttonNumber = 7;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://rrviego_buttons/${buttonNumber}.png`;
    return path;
  }

  function getMissFortuneForms() {
    const forms = [
      {
        id: 21997,
        name: "Zero Hour",
        colors: [],
        form_path: "MissFortune/Forms/Gun Goddess Miss Fortune Zero Hour.zip",
      },
      {
        id: 21998,
        name: "Royal Arms",
        colors: [],
        form_path: "MissFortune/Forms/Gun Goddess Miss Fortune Royal Arms.zip",
      },
      {
        id: 21999,
        name: "Starswarm",
        colors: [],
        form_path: "MissFortune/Forms/Gun Goddess Miss Fortune Starswarm.zip",
      },
    ];
    log.debug(
      `[getMissFortuneForms] Created ${forms.length} Gun Goddess Miss Fortune Forms with real IDs (21997-21999)`
    );
    return forms;
  }

  function getMissFortuneButtonIconPath(formId) {
    let buttonNumber;
    if (formId === 21016) {
      buttonNumber = 1;
    } else if (formId === 21997) {
      buttonNumber = 2;
    } else if (formId === 21998) {
      buttonNumber = 3;
    } else if (formId === 21999) {
      buttonNumber = 4;
    } else {
      buttonNumber = formId;
    }
    const path = `local-asset://ggmf_buttons/${buttonNumber}.png`;
    return path;
  }

  function getHolButtonIconPath(championId, chromaId, baseSkinId) {
    if (championId === 103 || baseSkinId === 103085) {
      let buttonNumber;
      if (chromaId === 103085) {
        buttonNumber = 1;
      } else if (chromaId === 103086) {
        buttonNumber = 2;
      } else if (chromaId === 103087) {
        buttonNumber = 3;
      } else {
        buttonNumber = chromaId;
      }
      const path = `local-asset://fakerahri_buttons/${buttonNumber}.png`;
      return path;
    }

    return null;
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

  function isSett(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 875066 || skinId === 875998 || skinId === 875999)
    );
  }

  function isSeraphine(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 147001 || skinId === 147002 || skinId === 147003)
    );
  }

  function isSona(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 37006 || skinId === 37998 || skinId === 37999)
    );
  }

  function isJinx(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 222060 || skinId === 222998 || skinId === 222999)
    );
  }

  function isKaisa(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 145070 || skinId === 145071 || skinId === 145999)
    );
  }

  function isViego(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 234043 || skinId === 234994 || skinId === 234995 || 
       skinId === 234996 || skinId === 234997 || skinId === 234998 || skinId === 234999)
    );
  }

  function isMissFortune(skinId) {
    return (
      Number.isFinite(skinId) &&
      (skinId === 21016 || skinId === 21997 || skinId === 21998 || skinId === 21999)
    );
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
    const styleId = "forms-wheel-button-css";
    if (document.getElementById(styleId)) {
      return;
    }

    const styleTag = document.createElement("style");
    styleTag.id = styleId;
    styleTag.textContent = CSS_RULES;
    document.head.appendChild(styleTag);
    log.debug("injected CSS rules");
  }

  function updateHoverButtonImage(button) {
    if (!button) return;
    if (hoverButtonNormalUrl) {
      button.style.backgroundImage = `url('${hoverButtonNormalUrl}')`;
      button.style.backgroundSize = "contain";
      button.style.backgroundRepeat = "no-repeat";
      button.style.backgroundPosition = "center";
      button.style.backgroundColor = "transparent";
      button.style.border = "none";
    } else {
      button.style.backgroundColor = "#c89b3c";
      button.style.backgroundImage = "none";
      button.style.border = "2px solid #010a13";
      button.style.borderRadius = "4px";
    }
  }

  function createFakeButton() {
    const button = document.createElement("div");
    button.className = BUTTON_CLASS;

    if (!hoverButtonNormalUrl && bridge) {
      bridge.send({
        type: "request-local-asset",
        assetPath: HOVER_BUTTON_ASSET,
        timestamp: Date.now(),
      });
    }
    if (!hoverButtonHoverUrl && bridge) {
      bridge.send({
        type: "request-local-asset",
        assetPath: HOVER_BUTTON_HOVER_ASSET,
        timestamp: Date.now(),
      });
    }

    updateHoverButtonImage(button);

    button.addEventListener("mouseenter", () => {
      if (hoverButtonHoverUrl) {
        button.style.backgroundImage = `url('${hoverButtonHoverUrl}')`;
        button.style.backgroundColor = "transparent";
        button.style.backgroundRepeat = "no-repeat";
        button.style.backgroundPosition = "center";
        button.style.border = "none";
      } else {
        button.style.backgroundColor = "#f0e6d2";
        button.style.border = "2px solid #c89b3c";
      }
    });

    button.addEventListener("mouseleave", () => {
      updateHoverButtonImage(button);
    });

    const handleClick = (e) => {
      e.stopPropagation();
      e.preventDefault();
      log.info("[FormsWheel] Forms button clicked!");
      const skinItem = button.closest(
        ".skin-selection-item, .thumbnail-wrapper"
      );
      if (skinItem) {
        const offset = getSkinOffset(skinItem);
        const isSwiftplayActive =
          skinItem.classList.contains("thumbnail-wrapper") &&
          skinItem.classList.contains("active-skin");
        log.info(`[FormsWheel] Skin offset: ${offset}, isSwiftplayActive: ${isSwiftplayActive}`);

        if (offset === 2 || isSwiftplayActive) {
          log.info(
            `[FormsWheel] Found valid skin item (offset=${offset}, swiftplay=${isSwiftplayActive}), opening panel`
          );
          toggleChromaPanel(button, skinItem);
        } else {
          log.info(
            `[FormsWheel] Skin offset is ${offset}, not 2, and not Swiftplay active. Panel will not open.`
          );
        }
      } else {
        log.warn("[FormsWheel] Could not find skin item for forms button");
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
          "[FormsWheel] Button hidden, closing panel and marking as non-interactive"
        );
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

  function handleChampionLocked(data) {
    const wasLocked = championLocked;
    championLocked = data.locked === true;

    log.debug(
      `[FormsWheel] Champion lock state updated: ${championLocked} (was: ${wasLocked})`
    );

    if (!championLocked && wasLocked) {
      log.debug("[FormsWheel] Champion unlocked - removing all chroma buttons");
      const allButtons = document.querySelectorAll(BUTTON_SELECTOR);
      allButtons.forEach((button) => button.remove());
    } else if (championLocked && !wasLocked) {
      log.debug("[FormsWheel] Champion locked - scanning for chroma buttons");
      setTimeout(() => {
        if (typeof scanSkinSelection === "function") {
          scanSkinSelection();
        }
      }, 100);
    }
  }

  function ensureFakeButton(skinItem) {
    if (!skinItem) {
      return;
    }

    const isWrapperMode = document.querySelector(".thumbnail-wrapper.active-skin") !== null;
    const isGenericParent =
      skinItem.classList.contains("skin-selection-item") &&
      !skinItem.classList.contains("thumbnail-wrapper");

    if (isWrapperMode && isGenericParent) {
      const existingButton = skinItem.querySelector(BUTTON_SELECTOR);
      if (existingButton) {
        existingButton.remove();
        Array.from(skinItem.children).forEach(child => {
          if (child.classList.contains(BUTTON_CLASS)) {
            child.remove();
          }
        });
      }
      return;
    }

    const isSwiftplayActive =
      skinItem.classList.contains("thumbnail-wrapper") &&
      skinItem.classList.contains("active-skin");

    if (!championLocked && !isSwiftplayActive) {
      const existingButton = skinItem.querySelector(BUTTON_SELECTOR);
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    const isCurrent = isCurrentSkinItem(skinItem);
    const currentSkinId = skinMonitorState?.skinId ?? null;

    const skinData = getCachedSkinData(skinItem);
    const itemSkinId = getSkinIdFromContext(skinData, skinItem);
    const skinIdToCheck = currentSkinId || itemSkinId;

    const isSupported =
      skinIdToCheck &&
      (isSupportedSkin(skinIdToCheck) || getSkinConfig(skinIdToCheck) !== null);
    const hasChromas = isSupported;

    if (isCurrent && !isSupported) {
      const existingButton = skinItem.querySelector(BUTTON_SELECTOR);
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    if (!isCurrent) {
      const existingButton = skinItem.querySelector(BUTTON_SELECTOR);
      if (existingButton) {
        existingButton.remove();
      }
      return;
    }

    let existingButton = skinItem.querySelector(BUTTON_SELECTOR);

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
        const fakeButton = createFakeButton();

        if (
          skinItem.classList.contains("thumbnail-wrapper") &&
          skinItem.classList.contains("active-skin")
        ) {
          skinItem.appendChild(fakeButton);
          existingButton = fakeButton;
          log.debug(
            `[FormsWheel] Placed button on Swiftplay thumbnail-wrapper for skin ${currentSkinId}`
          );
        } else {
          if (window.getComputedStyle(skinItem).position === "static") {
            skinItem.style.position = "relative";
          }
          skinItem.appendChild(fakeButton);
          existingButton = fakeButton;
        }

        emitBridgeLog("button_created", {
          skinId: currentSkinId,
          hasChromas,
          isSupported,
          championLocked,
        });
      }

      updateButtonVisibility(existingButton, hasChromas);
    } catch (e) {
      log.warn("Failed to create forms button", e);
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

    const hasWrappers = thumbnailWrappers.length > 0;

    thumbnailWrappers.forEach((wrapper) => ensureFakeButton(wrapper));

    skinItems.forEach((skinItem) => {
      if (hasWrappers) {
        const existingButton = skinItem.querySelector(BUTTON_SELECTOR);
        if (existingButton) {
          existingButton.remove();
        }
        Array.from(skinItem.children).forEach(child => {
          if (child.classList.contains(BUTTON_CLASS)) {
            child.remove();
          }
        });
        return;
      }

      ensureFakeButton(skinItem);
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

    const baseSkinId = extractSkinIdFromData(skinData);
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

    if (baseSkinId === 82054 || baseSkinId === 82998 || baseSkinId === 82999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Sahn Uzal Mordekaiser detected (base skin: 82054) - using local Forms data`
        );
        const forms = getMordekaiserForms();
        const baseFormId = 82054;
        const mordekaiserChampionId = 82;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            mordekaiserChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              mordekaiserChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 25080 || baseSkinId === 25999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Spirit Blossom Morgana detected (base skin: 25080) - using local Forms data`
        );
        const forms = getMorganaForms();
        const baseFormId = 25080;
        const morganaChampionId = skinConfig.championId;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            morganaChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              morganaChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 875066 || baseSkinId === 875998 || baseSkinId === 875999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Radiant Sett detected (base skin: 875066) - using local Forms data`
        );
        const forms = getSettForms();
        const baseFormId = 875066;
        const settChampionId = 875;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            settChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              settChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 147001 || baseSkinId === 147002 || baseSkinId === 147003) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] KDA Seraphine detected (base skin: 147001) - using local Forms data`
        );
        const forms = getSeraphineForms();
        const baseFormId = 147001;
        const seraphineChampionId = 147;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            seraphineChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              seraphineChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 37006 || baseSkinId === 37998 || baseSkinId === 37999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] DJ Sona detected (base skin: 37006) - using local Forms data`
        );
        const forms = getSonaForms();
        const baseFormId = 37006;
        const sonaChampionId = 37;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            sonaChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              sonaChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 222060 || baseSkinId === 222998 || baseSkinId === 222999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Arcane Fractured Jinx detected (base skin: 222060) - using local Forms data`
        );
        const forms = getJinxForms();
        const baseFormId = 222060;
        const jinxChampionId = 222;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            jinxChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              jinxChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 145070 || baseSkinId === 145071 || baseSkinId === 145999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Uzi Kaisa detected (base skin: 145070) - using local Forms data`
        );
        const forms = getKaisaForms();
        const baseFormId = 145070;
        const kaisaChampionId = 145;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            kaisaChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              kaisaChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 234043 || baseSkinId === 234994 || baseSkinId === 234995 || 
        baseSkinId === 234996 || baseSkinId === 234997 || baseSkinId === 234998 || baseSkinId === 234999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Viego detected (base skin: 234043) - using local Forms data`
        );
        const forms = getViegoForms();
        const baseFormId = 234043;
        const viegoChampionId = 234;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Default",
          imagePath: getLocalPreviewPath(
            viegoChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              viegoChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 21016 || baseSkinId === 21997 || baseSkinId === 21998 || baseSkinId === 21999) {
      const skinConfig = getSkinConfig(baseSkinId);
      if (skinConfig && isSupportedSkin(baseSkinId)) {
        log.debug(
          `[getChromaData] Gun Goddess Miss Fortune detected (base skin: 21016) - using local Forms data`
        );
        const forms = getMissFortuneForms();
        const baseFormId = 21016;
        const missFortuneChampionId = 21;

        const baseSkinChroma = {
          id: baseFormId,
          name: "Scarlet Fair",
          imagePath: getLocalPreviewPath(
            missFortuneChampionId,
            baseFormId,
            baseFormId,
            true
          ),
          colors: [],
          primaryColor: null,
          selected: false,
          locked: false,
          buttonIconPath: `local-asset://${skinConfig.buttonFolder}/1.png`,
        };

        const formList = forms.map((form, index) => {
          const buttonIconPath = `local-asset://${skinConfig.buttonFolder}/${index + 2
            }.png`;
          return {
            id: form.id,
            name: form.name,
            imagePath: getLocalPreviewPath(
              missFortuneChampionId,
              baseFormId,
              form.id,
              false
            ),
            colors: form.colors || [],
            primaryColor: null,
            selected: false,
            locked: false,
            buttonIconPath: buttonIconPath,
            form_path: form.form_path,
          };
        });

        const allChromas = [baseSkinChroma, ...formList];
        return markSelectedChroma(allChromas, currentSkinId);
      }
    }

    if (baseSkinId === 103085 || baseSkinId === 103086 || baseSkinId === 103087) {
      log.debug(
        `[getChromaData] Risen Legend Ahri detected (base skin: 103085) - using local HOL chroma data`
      );
      const holChromas = getAhriHolChromas();
      const actualBaseSkinId = 103085;
      const ahriChampionId = 103;

      const baseSkinChroma = {
        id: actualBaseSkinId,
        name: "Default",
        imagePath: getLocalPreviewPath(
          ahriChampionId,
          actualBaseSkinId,
          actualBaseSkinId,
          true
        ),
        colors: [],
        primaryColor: null,
        selected: false,
        locked: false,
        buttonIconPath: getHolButtonIconPath(
          ahriChampionId,
          actualBaseSkinId,
          actualBaseSkinId
        ),
      };

      const holChromaList = holChromas.map((chroma) => ({
        id: chroma.id,
        name: chroma.name,
        imagePath: getLocalPreviewPath(
          ahriChampionId,
          actualBaseSkinId,
          chroma.id,
          false
        ),
        colors: chroma.colors || [],
        primaryColor: null,
        selected: false,
        locked: false,
        buttonIconPath: getHolButtonIconPath(
          ahriChampionId,
          chroma.id,
          actualBaseSkinId
        ),
      }));

      const allChromas = [baseSkinChroma, ...holChromaList];
      return markSelectedChroma(allChromas, currentSkinId);
    }

    if (Array.isArray(skinData.chromas) && skinData.chromas.length > 0) {
      log.debug(
        `[getChromaData] Found ${skinData.chromas.length} chromas directly in skinData (official client method)`
      );
      const baseSkinId = extractSkinIdFromData(skinData);
      const championId = getChampionIdFromContext(skinData, baseSkinId, null);

      const defaultImagePath =
        championId && baseSkinId
          ? `/lol-game-data/assets/v1/champion-chroma-images/${championId}/${baseSkinId}.png`
          : null;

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
      const baseSkinId = extractSkinIdFromData(skinData);
      const championId = getChampionIdFromContext(skinData, baseSkinId, null);
      registerChromaChildren(baseSkinId, childSkins);

      const defaultImagePath =
        championId && baseSkinId
          ? `/lol-game-data/assets/v1/champion-chroma-images/${championId}/${baseSkinId}.png`
          : null;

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

      const defaultImagePath =
        championId && baseSkinId
          ? `/lol-game-data/assets/v1/champion-chroma-images/${championId}/${baseSkinId}.png`
          : null;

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
      `[FormsWheel] createChromaPanel called with ${chromas.length} chromas`
    );
    log.debug("createChromaPanel details:", {
      skinData,
      chromas,
      buttonElement,
    });

    if (!buttonElement) {
      log.warn("[FormsWheel] Cannot create panel: button element not provided");
      return;
    }

    const buttonVisible =
      buttonElement.offsetParent !== null &&
      buttonElement.style.display !== "none" &&
      buttonElement.style.opacity !== "0";
    if (!buttonVisible) {
      log.warn("[FormsWheel] Cannot create panel: button element not visible");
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
          "[FormsWheel] Using cached ARAM background image for chroma panel"
        );
      } else {
        requestAramBackgroundImage();
        log.debug(
          "[FormsWheel] ARAM mode detected - requesting ARAM background image"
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

      const baseSkinId = getBaseSkinId(chroma.id) || chroma.id;
      const skinConfig = getSkinConfig(baseSkinId);

      if (skinConfig && isSupportedSkin(baseSkinId)) {
        const assetFileName = `${index + 1}.png`;
        const iconPath = `${skinConfig.buttonFolder}/${assetFileName}`;

        if (bridge) bridge.send({
          type: "request-local-asset",
          assetPath: iconPath,
          chromaId: chroma.id,
          timestamp: Date.now(),
        });

        pendingLocalAssets.set(chroma.id, { contents, chroma });

        log.debug(
          `[FormsWheel] Requested local button icon: ${iconPath} for chroma ${chroma.id}`
        );

        contents.style.background = "";
        contents.style.backgroundImage = "";
        contents.style.backgroundColor = "#1e2328";
        contents.style.backgroundSize = "cover";
        contents.style.backgroundPosition = "center";
        contents.style.backgroundRepeat = "no-repeat";
        log.debug(
          `[FormsWheel] Button ${index + 1}: ${chroma.name
          } - using custom asset button from ${skinConfig.buttonFolder
          } (placeholder until Python serves)`
        );
      } else if (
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
          `[FormsWheel] Requested local button icon: ${iconPath} for chroma ${chroma.id}`
        );

        contents.style.background = "";
        contents.style.backgroundImage = "";
        contents.style.backgroundColor = "#1e2328";
        contents.style.backgroundSize = "cover";
        contents.style.backgroundPosition = "center";
        contents.style.backgroundRepeat = "no-repeat";
        log.debug(
          `[FormsWheel] Button ${index + 1}: ${chroma.name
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
            `[FormsWheel] Button ${index + 1}: ${chroma.name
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
              `[FormsWheel] Button ${index + 1}: ${chroma.name
              } with color ${color}`
            );
          } else if (chroma.imagePath) {
            contents.style.background = `url('${chroma.imagePath}')`;
            contents.style.backgroundSize = "cover";
            contents.style.backgroundPosition = "center";
            contents.style.backgroundRepeat = "no-repeat";
            log.debug(
              `[FormsWheel] Button ${index + 1}: ${chroma.name} with image ${chroma.imagePath
              }`
            );
          } else {
            contents.style.background =
              "linear-gradient(135deg, #f0e6d2 0%, #f0e6d2 50%, #f0e6d2 50%, #f0e6d2 100%)";
            contents.style.backgroundSize = "cover";
            contents.style.backgroundPosition = "center";
            contents.style.backgroundRepeat = "no-repeat";
            log.debug(
              `[FormsWheel] Button ${index + 1}: ${chroma.name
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
          `[FormsWheel] Chroma button clicked: ${chroma.name} (ID: ${chroma.id}, locked: ${chroma.locked})`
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

    log.info(`[FormsWheel] Created ${buttonCount} chroma buttons in panel`);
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
            `[FormsWheel] Requested local preview for champion ${championId}, skin ${skinId}, chroma ${chromaId}`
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
    buttons.forEach((button) => {
      const content = button.querySelector(".content");
      if (!content) {
        log.debug(
          `[FormsWheel] Button color update: no .content element found`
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
            `[FormsWheel] Requested button icon for chroma selection button: ${iconPath} for chroma ${selectedChromaData.id} (chromaIdChanged: ${chromaIdChanged})`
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
              `[FormsWheel] Button icon: using placeholder until Python serves ${iconPath}`
            );
          } else {
            log.debug(
              `[FormsWheel] Button icon: keeping existing icon visible while new icon loads for chroma ${selectedChromaData.id}`
            );
          }
        } else {
          log.debug(
            `[FormsWheel] Button icon already loaded and pending for chroma ${selectedChromaData.id}, keeping existing icon`
          );
        }
        return;
      }

      const isElementalistLux =
        selectedChromaData &&
        (selectedChromaData.id === 99007 ||
          (selectedChromaData.id >= 99991 && selectedChromaData.id <= 99999));
      const isMorgana =
        selectedChromaData &&
        (selectedChromaData.id === 25080 || selectedChromaData.id === 25999);
      const isKaisa =
        selectedChromaData &&
        (selectedChromaData.id === 145070 || selectedChromaData.id === 145071 || selectedChromaData.id === 145999);
      const isHolChroma =
        selectedChromaData &&
        (selectedChromaData.id === 103085 ||
          selectedChromaData.id === 103086 ||
          selectedChromaData.id === 103087);
      const isDefault =
        !selectedChromaData ||
        (selectedChromaData.name === "Default" &&
          !isElementalistLux &&
          !isMorgana &&
          !isKaisa &&
          !isHolChroma) ||
        (!selectedChromaData.primaryColor &&
          !isElementalistLux &&
          !isMorgana &&
          !isKaisa &&
          !isHolChroma) ||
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
        log.debug(`[FormsWheel] Button color: default (no color)`);
      } else {
        const color = selectedChromaData.primaryColor.startsWith("#")
          ? selectedChromaData.primaryColor
          : `#${selectedChromaData.primaryColor}`;
        content.style.setProperty("background", color, "important");
        content.style.setProperty("background-color", color, "important");
        content.style.setProperty("background-image", "none", "important");
        content.style.setProperty("background-size", "cover", "important");
        log.debug(
          `[FormsWheel] Button color updated: ${color} (chroma ID: ${selectedChromaData.id}, name: ${selectedChromaData.name})`
        );
      }
    });
  }

  function selectChroma(
    chroma,
    allChromas,
    chromaImage,
    clickedButton,
    scrollable
  ) {
    log.info(
      `[FormsWheel] selectChroma called for: ${chroma.name} (ID: ${chroma.id})`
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
      `[FormsWheel] Sending chroma selection to Python: ID=${chroma.id}, championId=${championId}, baseSkinId=${baseSkinId}`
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
      log.info("[FormsWheel] Closing panel after chroma selection");
      panel.remove();
    }
  }

  function toggleChromaPanel(buttonElement, skinItem) {
    log.info("[FormsWheel] toggleChromaPanel called");

    if (!buttonElement) {
      log.warn(
        "[FormsWheel] Cannot open panel: chroma button element not provided"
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
        "[FormsWheel] Cannot open panel: chroma button not visible or no chromas"
      );
      return;
    }

    const existingPanel = document.getElementById(PANEL_ID);
    if (existingPanel) {
      log.info("[FormsWheel] Closing existing panel");
      existingPanel.remove();
      return;
    }

    log.info("[FormsWheel] Opening chroma panel...");
    log.debug("Extracting skin data...");
    let skinData = getCachedSkinData(skinItem);

    if (!skinData || !extractSkinIdFromData(skinData)) {
      log.info(
        "[FormsWheel] Could not extract skin data from DOM, using skin state data"
      );
      if (skinMonitorState && skinMonitorState.skinId) {
        skinData = {
          id: skinMonitorState.skinId,
          skinId: skinMonitorState.skinId,
          championId: skinMonitorState.championId,
          name: skinMonitorState.name,
        };
        log.info("[FormsWheel] Using skin state data:", {
          skinId: skinData.skinId,
          championId: skinData.championId,
          name: skinData.name,
        });
      } else {
        log.warn(
          "[FormsWheel] Could not extract skin data from skin item and no skin state available",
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
      log.info("[FormsWheel] Skin data extracted from DOM:", {
        skinId: extractSkinIdFromData(skinData),
        championId: skinData?.championId,
        name: skinData?.name,
      });
    }

    log.info("[FormsWheel] Getting chroma data...");

    const championId = getChampionIdFromContext(
      skinData,
      extractSkinIdFromData(skinData),
      skinItem
    );
    log.info(
      `[FormsWheel] Champion ID: ${championId}, Cache has data: ${championId ? championSkinCache.has(championId) : "N/A"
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
    log.info(`[FormsWheel] Chromas found: ${chromas.length} total`);
    log.info(
      "[FormsWheel] Chroma details:",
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
        "[FormsWheel] No chromas found for this skin, creating with default"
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
      `[FormsWheel] Creating chroma panel with ${chromas.length} chromas...`
    );
    createChromaPanel(skinData, chromas, buttonElement);
    log.info(
      `[FormsWheel] Chroma panel opened successfully with ${chromas.length} chroma buttons`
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

      if (
        skinMonitorState &&
        skinMonitorState.hasChromas &&
        skinMonitorState.championId &&
        skinMonitorState.skinId
      ) {
        const championId = skinMonitorState.championId;
        if (!championSkinCache.has(championId)) {
          log.info(
            `[FormsWheel] Proactively fetching champion ${championId} data for initial skin ${skinMonitorState.skinId} with chromas`
          );
          fetchChampionSkinData(championId)
            .then(() => {
              log.info(
                `[FormsWheel] Successfully fetched champion ${championId} data (initial)`
              );
            })
            .catch((err) => {
              log.warn(
                `[FormsWheel] Failed to proactively fetch champion ${championId} data (initial)`,
                err
              );
            });
        } else {
          log.info(
            `[FormsWheel] Champion ${championId} data already cached (initial), skipping fetch`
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

      if (prevState && prevState.skinId !== detail?.skinId) {
        selectedChromaData = null;
        updateChromaButtonColor();
      }

      if (detail && detail.hasChromas && detail.championId && detail.skinId) {
        const championId = detail.championId;
        const skinId = detail.skinId;

        const shouldFetch =
          !championSkinCache.has(championId) ||
          (prevState && prevState.skinId !== skinId);

        if (shouldFetch) {
          log.info(
            `[FormsWheel] Proactively fetching champion ${championId} data for skin ${skinId} with chromas`
          );
          fetchChampionSkinData(championId)
            .then(() => {
              log.info(
                `[FormsWheel] Successfully fetched champion ${championId} data`
              );
              try {
                scanSkinSelection();
              } catch (e) {
                log.debug("scanSkinSelection failed after champion fetch", e);
              }
            })
            .catch((err) => {
              log.warn(
                `[FormsWheel] Failed to proactively fetch champion ${championId} data`,
                err
              );
            });
        } else {
          log.info(
            `[FormsWheel] Champion ${championId} data already cached, skipping proactive fetch`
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

      bridge.onReady(() => {
        if (!hoverButtonNormalUrl) {
          bridge.send({ type: "request-local-asset", assetPath: HOVER_BUTTON_ASSET, timestamp: Date.now() });
        }
        if (!hoverButtonHoverUrl) {
          bridge.send({ type: "request-local-asset", assetPath: HOVER_BUTTON_HOVER_ASSET, timestamp: Date.now() });
        }
      });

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
