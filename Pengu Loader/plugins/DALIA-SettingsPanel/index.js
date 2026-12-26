(function initSettingsPanel() {
  const LOG_PREFIX = "[Dalia-SettingsPanel]";
  const PANEL_ID = "dalia-settings-panel";
  const FLYOUT_ID = "dalia-settings-flyout";

  const t = (text, vars) =>
    window.DaliaI18n
      ? window.DaliaI18n.t(text, vars)
      : text.replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? String(vars[k]) : m));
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

  let settingsPanel = null;
  let currentSettings = {
    gamePath: "",
    gamePathValid: true,
    version: "",
  };
  let pathValidationTimeout = null;

  function getCSSRules() {
    return `
    @font-face {
      font-family: "Beaufort for LOL";
      src: url("http://127.0.0.1:${window.__daliaBridge ? window.__daliaBridge.port : 50000}/asset/BeaufortforLOL-Regular.ttf") format("truetype");
      font-weight: normal;
      font-style: normal;
      font-display: swap;
    }
    
    @font-face {
      font-family: "Beaufort for LOL";
      src: url("http://127.0.0.1:${window.__daliaBridge ? window.__daliaBridge.port : 50000}/asset/BeaufortforLOL-Bold.ttf") format("truetype");
      font-weight: bold;
      font-style: normal;
      font-display: swap;
    }

    #${PANEL_ID} {
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      z-index: 10000;
      pointer-events: none;
    }
    
    lol-uikit-flyout-frame#${FLYOUT_ID},
    #${FLYOUT_ID} {
      min-width: 340px !important;
      max-width: 380px !important;
      background: transparent !important;
      background-color: transparent !important;
      background-image: none !important;
      border-radius: 0 !important;
      padding: 0 !important;
      color: #a09b8c;
      font-family: "LoL Body", Arial, "Helvetica Neue", Helvetica, sans-serif;
      -webkit-font-smoothing: subpixel-antialiased;
      display: flex !important;
      flex-direction: column !important;
      align-items: center !important;
      box-shadow: none !important;
      border: none !important;
      margin: 0 !important;
      overflow: visible !important;
      transform-origin: top center !important;
    }
    
    lol-uikit-flyout-frame#${FLYOUT_ID}::before,
    lol-uikit-flyout-frame#${FLYOUT_ID}::after,
    #${FLYOUT_ID}::before,
    #${FLYOUT_ID}::after {
      display: none !important;
      background: none !important;
      background-color: transparent !important;
      background-image: none !important;
      content: none !important;
    }
    
    lol-uikit-flyout-frame#${FLYOUT_ID} lc-flyout-content,
    lol-uikit-flyout-frame#${FLYOUT_ID} .lc-flyout-content,
    #${FLYOUT_ID} lc-flyout-content,
    #${FLYOUT_ID} .lc-flyout-content {
      background: #010a13 !important;
      border-radius: 0 !important;
      padding: 18px 20px 12px !important;
      width: 100% !important;
      box-sizing: border-box !important;
      border: none !important;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5) !important;
      margin: 0 !important;
    }
    
    #${FLYOUT_ID} .settings-header {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      width: 100%;
      padding-bottom: 12px;
      border-bottom: 1px solid #463714;
    }
    #${FLYOUT_ID} .settings-title {
      font-family: "LoL Display", "Beaufort for LOL", "Times New Roman", serif;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      color: #f0e6d2;
    }
    #${FLYOUT_ID} .settings-version {
      font-size: 11px;
      letter-spacing: 0.025em;
      color: #5b5a56;
    }

    #${FLYOUT_ID} .settings-notice {
      width: 100%;
      padding: 10px 0;
      font-size: 12px;
      line-height: 16px;
      color: #c8aa6e;
    }

    #${FLYOUT_ID} .settings-list {
      width: 100%;
    }
    #${FLYOUT_ID} .settings-row {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 12px 0;
      border-bottom: 1px solid #1e2328;
      font-size: 14px;
      line-height: 18px;
      letter-spacing: 0.025em;
      color: #a09b8c;
      cursor: pointer;
      transition: color 150ms;
    }
    #${FLYOUT_ID} .settings-list .settings-row:last-child {
      border-bottom: none;
    }
    #${FLYOUT_ID} .settings-row:hover,
    #${FLYOUT_ID} .settings-row:focus-within {
      color: #f0e6d2;
    }
    #${FLYOUT_ID} .settings-row span {
      min-width: 0;
      overflow-wrap: anywhere;
    }

    #${FLYOUT_ID} .settings-checkbox {
      appearance: none;
      -webkit-appearance: none;
      flex-shrink: 0;
      width: 16px;
      height: 16px;
      margin: 0;
      box-sizing: border-box;
      border: 1px solid #785a28;
      border-radius: 0;
      background: #010a13 center / 12px 12px no-repeat;
      outline: none;
      cursor: pointer;
      transition: border-color 150ms;
    }
    #${FLYOUT_ID} .settings-checkbox:checked {
      border-color: #c8aa6e;
      background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12'%3E%3Cpath d='M1.5 6.2l3 3.1 6-7' fill='none' stroke='%23c8aa6e' stroke-width='2'/%3E%3C/svg%3E");
    }
    #${FLYOUT_ID} .settings-row:hover .settings-checkbox,
    #${FLYOUT_ID} .settings-checkbox:focus-visible {
      border-color: #f0e6d2;
    }
    #${FLYOUT_ID} .settings-checkbox:disabled {
      opacity: 0.5;
      cursor: default;
    }
    #${FLYOUT_ID} .settings-row:has(.settings-checkbox:disabled) {
      color: #5b5a56;
      cursor: default;
    }

    #${FLYOUT_ID} .settings-path {
      width: 100%;
      padding: 12px 0 8px;
      border-top: 1px solid #1e2328;
    }
    #${FLYOUT_ID} .settings-label {
      display: block;
      margin-bottom: 8px;
      font-size: 12px;
      letter-spacing: 0.025em;
      color: #a09b8c;
    }
    #${FLYOUT_ID} .settings-input {
      width: 100%;
      padding: 7px 10px;
      box-sizing: border-box;
      background: rgba(0, 0, 0, 0.7);
      border: 1px solid #785a28;
      border-radius: 0;
      box-shadow: 0 0 0 1px #010a13 inset;
      color: #f0e6d2;
      font: 13px "LoL Body", Arial, "Helvetica Neue", Helvetica, sans-serif;
    }
    #${FLYOUT_ID} .settings-input::placeholder {
      color: #5b5a56;
      opacity: 1;
    }
    #${FLYOUT_ID} .settings-input:focus {
      outline: none;
      border-color: #c8aa6e;
    }
    #${FLYOUT_ID} .settings-status {
      margin-left: 8px;
      font-size: 14px;
    }
    `;
  }

  function log(level, message, data = null) {
    const consoleMethod =
      level === "error"
        ? console.error
        : level === "warn"
          ? console.warn
          : console.log;
    consoleMethod(`${LOG_PREFIX} ${message}`, data || "");
  }

  function handleSettingsData(payload) {
    currentSettings = {
      gamePath: payload.gamePath || "",
      gamePathValid: payload.gamePathValid !== false,
      version: payload.version || "",
    };
    const badge = document.getElementById("dalia-version-badge");
    if (badge && payload.version) {
      badge.textContent = `v${payload.version}`;
    }
    handleAppearOffline(payload.appearOffline);
    handleAutoAccept(payload.autoAccept);
    updateSettingsForm();
    log("info", "Settings data received", currentSettings);
  }

  let _flyoutRepositionTimer = null;

  let appearOffline = false;
  function handleAppearOffline(enabled) {
    appearOffline = Boolean(enabled);
    const checkbox = document.getElementById("appear-offline-checkbox");
    if (checkbox) checkbox.checked = appearOffline;
  }

  function updateProgramOptions() {
    const closed = !bridge?.ready;
    for (const id of ["appear-offline-checkbox", "auto-accept-checkbox"]) {
      const checkbox = document.getElementById(id);
      if (checkbox) checkbox.disabled = closed;
    }
    const notice = document.getElementById("dalia-closed-notice");
    if (notice) notice.style.display = closed ? "" : "none";
  }

  let autoAccept = false;
  function handleAutoAccept(enabled) {
    autoAccept = Boolean(enabled);
    const checkbox = document.getElementById("auto-accept-checkbox");
    if (checkbox) checkbox.checked = autoAccept;
  }

  window.addEventListener("dalia-i18n-changed", () => {
    const navItem = document.querySelector("lol-uikit-navigation-item.menu_item_Golden.Dalia");
    if (settingsPanel && document.getElementById(PANEL_ID) && navItem) {
      createSettingsFlyout(navItem);
    }
  });

  function handlePathValidationResult(payload) {
    const pathInput = document.getElementById("game-path-input");
    const pathStatus = document.getElementById("path-status");

    if (!pathInput || !pathStatus) {
      return;
    }

    const currentPath = pathInput.value.trim();
    if (payload.gamePath === currentPath) {
      const isValid = payload.valid === true;
      pathStatus.textContent = isValid ? "✅" : "❌";

      if (isValid) {
        currentSettings.gamePath = currentPath;
        currentSettings.gamePathValid = true;
      }
    }
  }

  function createSettingsFlyout(navItem) {
    const existingPanel = document.getElementById(PANEL_ID);
    if (existingPanel) {
      existingPanel.remove();
    }

    const panel = document.createElement("div");
    panel.id = PANEL_ID;
    panel.style.position = "fixed";
    panel.style.top = "0";
    panel.style.left = "0";
    panel.style.width = "100%";
    panel.style.height = "100%";
    panel.style.zIndex = "10000";
    panel.style.pointerEvents = "none";
    document.body.appendChild(panel);

    const backdrop = document.createElement("div");
    backdrop.style.position = "fixed";
    backdrop.style.top = "0";
    backdrop.style.left = "0";
    backdrop.style.width = "100%";
    backdrop.style.height = "100%";
    backdrop.style.zIndex = "9999";
    backdrop.style.background = "transparent";
    backdrop.style.pointerEvents = "all";
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) {
        closeSettingsPanel();
      }
    });
    panel.appendChild(backdrop);

    const tabRect = navItem.getBoundingClientRect();

    let flyoutFrame;
    try {
      flyoutFrame = document.createElement("lol-uikit-flyout-frame");
      flyoutFrame.id = FLYOUT_ID;
      flyoutFrame.className = "flyout";
      flyoutFrame.setAttribute("orientation", "bottom");
      flyoutFrame.setAttribute("animated", "true");
      flyoutFrame.setAttribute("show", "true");
    } catch (e) {
      log("debug", "Could not create custom element, using div", e);
      flyoutFrame = document.createElement("div");
      flyoutFrame.id = FLYOUT_ID;
      flyoutFrame.className = "flyout";
    }

    flyoutFrame.style.position = "absolute";
    flyoutFrame.style.overflow = "visible";
    flyoutFrame.style.top = `${tabRect.bottom + 17}px`;
    flyoutFrame.style.left = `${tabRect.left + tabRect.width / 2}px`;
    flyoutFrame.style.transform = "translateX(-50%)";
    flyoutFrame.style.zIndex = "10001";
    flyoutFrame.style.pointerEvents = "all";
    flyoutFrame.style.setProperty("background", "transparent", "important");
    flyoutFrame.style.setProperty(
      "background-color",
      "transparent",
      "important"
    );
    flyoutFrame.style.setProperty("background-image", "none", "important");
    flyoutFrame.style.setProperty("border", "none", "important");
    flyoutFrame.style.setProperty("box-shadow", "none", "important");
    flyoutFrame.style.setProperty("margin", "0", "important");
    flyoutFrame.style.setProperty("padding", "0", "important");
    flyoutFrame.style.setProperty("overflow", "visible", "important");

    if (flyoutFrame.classList) {
      flyoutFrame.classList.forEach((cls) => {
        if (cls.includes("background") || cls.includes("bg-")) {
          flyoutFrame.classList.remove(cls);
        }
      });
    }

    flyoutFrame.addEventListener("click", (e) => {
      e.stopPropagation();
    });

    let flyoutContent;
    try {
      flyoutContent = document.createElement("lc-flyout-content");
    } catch (e) {
      log("debug", "Could not create lc-flyout-content, using div", e);
      flyoutContent = document.createElement("div");
      flyoutContent.className = "lc-flyout-content";
    }

    const form = document.createElement("div");
    form.style.width = "100%";
    form.style.display = "flex";
    form.style.flexDirection = "column";
    form.style.alignItems = "center";

    const header = document.createElement("div");
    header.className = "settings-header";
    const title = document.createElement("div");
    title.className = "settings-title";
    title.textContent = t("Settings");
    const versionBadge = document.createElement("span");
    versionBadge.id = "dalia-version-badge";
    versionBadge.className = "settings-version";
    versionBadge.textContent = currentSettings.version ? `v${currentSettings.version}` : "";
    header.append(title, versionBadge);
    form.appendChild(header);

    const list = document.createElement("div");
    list.className = "settings-list";

    function appendSettingsCheckbox(id, label) {
      const row = document.createElement("label");
      row.className = "settings-row";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.className = "settings-checkbox";
      checkbox.id = id;
      const text = document.createElement("span");
      text.textContent = label;
      row.append(checkbox, text);
      list.appendChild(row);
      return checkbox;
    }
    const offline = appendSettingsCheckbox("appear-offline-checkbox", t("Appear offline"));
    offline.checked = appearOffline;
    offline.addEventListener("change", () => bridge?.send({ type: "appear-offline", enabled: offline.checked }));
    const accept = appendSettingsCheckbox("auto-accept-checkbox", t("Accept matches automatically"));
    accept.checked = autoAccept;
    accept.addEventListener("change", () => bridge?.send({ type: "auto-accept", enabled: accept.checked }));
    appendClientCheckboxes(appendSettingsCheckbox);
    const closedNotice = document.createElement("div");
    closedNotice.id = "dalia-closed-notice";
    closedNotice.className = "settings-notice";
    closedNotice.textContent = t("Dalia is closed. Open the program to use these options.");
    form.append(closedNotice, list);

    const pathSection = document.createElement("div");
    pathSection.id = "game-path-section";
    pathSection.style.display = currentSettings.gamePathValid ? "none" : "";
    pathSection.className = "settings-path";

    const pathLabel = document.createElement("label");
    pathLabel.className = "settings-label";
    pathLabel.textContent = t("League of Legends Game Path:");
    pathSection.appendChild(pathLabel);

    const pathInputWrapper = document.createElement("div");
    pathInputWrapper.style.display = "flex";
    pathInputWrapper.style.alignItems = "center";

    const pathInput = document.createElement("input");
    pathInput.type = "text";
    pathInput.className = "settings-input";
    pathInput.id = "game-path-input";
    pathInput.placeholder = "C:\\Riot Games\\League of Legends\\Game";
    pathInput.addEventListener("input", () => {
      updatePathStatus();
    });
    pathInputWrapper.appendChild(pathInput);

    const pathStatus = document.createElement("span");
    pathStatus.className = "settings-status";
    pathStatus.id = "path-status";
    pathStatus.textContent = "";
    pathInputWrapper.appendChild(pathStatus);
    pathSection.appendChild(pathInputWrapper);
    form.appendChild(pathSection);

    flyoutContent.appendChild(form);
    flyoutFrame.appendChild(flyoutContent);
    panel.appendChild(flyoutFrame);

    settingsPanel = panel;

    _flyoutRepositionTimer = setTimeout(() => {
      if (!settingsPanel || !document.getElementById(PANEL_ID)) return;
      const liveFlyout = document.getElementById(FLYOUT_ID);
      if (!liveFlyout) return;
      const updatedTabRect = navItem.getBoundingClientRect();
      liveFlyout.style.top = `${updatedTabRect.bottom + 17}px`;
      liveFlyout.style.left = `${updatedTabRect.left + updatedTabRect.width / 2}px`;
      liveFlyout.style.transform = "translateX(-50%)";
    }, 0);

    updateProgramOptions();
    requestSettings();
  }

  function appendClientCheckboxes(append) {
    const background = window.__daliaBackground;
    if (background) {
      const moving = append("moving-background-checkbox", t("Moving background"));
      moving.checked = background.isMoving();
      moving.addEventListener("change", () => background.setMoving(moving.checked));
    }

    const client = window.__daliaLightClient;
    if (!client) return;

    const light = append("light-client-checkbox", t("Light client"));
    light.checked = client.isEnabled();
    light.addEventListener("change", () => client.setEnabled(light.checked));

    const closes = append("close-in-game-checkbox", t("Close the client during games"));
    const showCurrent = () => client.closesDuringGame()
      .then((current) => {
        closes.checked = current;
        closes.disabled = false;
      })
      .catch((error) => log("warn", "Could not read the client's settings", { error: String(error) }));
    closes.disabled = true;
    closes.addEventListener("change", () => {
      closes.disabled = true;
      client.setClosesDuringGame(closes.checked)
        .catch((error) => log("warn", "Could not change the client's settings", { error: String(error) }))
        .then(showCurrent);
    });
    showCurrent();
  }

  function updateSettingsForm() {
    const pathSection = document.getElementById("game-path-section");
    const pathInput = document.getElementById("game-path-input");
    if (pathSection && pathInput) {
      pathSection.style.display = currentSettings.gamePathValid ? "none" : "";
      if (document.activeElement !== pathInput) {
        pathInput.value = currentSettings.gamePath;
        document.getElementById("path-status").textContent = currentSettings.gamePath ? "❌" : "";
      }
    }

    const versionBadge = document.getElementById("dalia-version-badge");
    if (versionBadge && currentSettings.version) {
      versionBadge.textContent = `v${currentSettings.version}`;
    }
  }

  function updatePathStatus() {
    const pathInput = document.getElementById("game-path-input");
    const pathStatus = document.getElementById("path-status");

    if (!pathInput || !pathStatus) {
      return;
    }

    const path = pathInput.value.trim();
    if (path.length === 0) {
      pathStatus.textContent = "";
      return;
    }

    pathStatus.textContent = "⏳";

    if (pathValidationTimeout) {
      clearTimeout(pathValidationTimeout);
    }

    pathValidationTimeout = setTimeout(() => {
      saveGamePath(path);
    }, 500);
  }

  function saveGamePath(path) {
    if (!path || !path.trim()) {
      return;
    }

    if (bridge) bridge.send({
      type: "game-path-save",
      gamePath: path.trim(),
    });
  }

  function requestSettings() {
    if (bridge) bridge.send({
      type: "settings-request",
    });
  }

  function closeSettingsPanel() {
    if (!settingsPanel) return;

    const navItem = document.querySelector(".menu_item_Golden");
    if (navItem) {
      navItem.removeAttribute("active")
      setTimeout(() => {
        const lit = [...document.querySelectorAll(".main-navigation-menu-item[active]")];
        if (settingsPanel || !lit.includes(navItem)) return;
        navItem.removeAttribute("active");
        if (lit.length === 1 && lastActiveNavItem) lastActiveNavItem.setAttribute("active", true);
      }, 300);
    }

    const lastActiveNavItem = document.querySelector(".main-nav-bar > * > lol-uikit-navigation-item[daliaLastActive]");
    if (lastActiveNavItem) {
      lastActiveNavItem.removeAttribute("daliaLastActive")
      lastActiveNavItem.setAttribute("active", true);
    }

    try {
      if (_flyoutRepositionTimer) {
        clearTimeout(_flyoutRepositionTimer);
        _flyoutRepositionTimer = null;
      }
    } catch (e) {}

    const cleanup = () => {
      try {
        if (settingsPanel) settingsPanel.remove();
      } catch (e) {}
      settingsPanel = null;
    };

    let flyout = null;
    try {
      flyout = document.getElementById(FLYOUT_ID);
    } catch (e) {
      flyout = null;
    }

    if (flyout) {
      try {
        flyout.style.pointerEvents = "none";
      } catch (e) {}

      try {
        const baseTransform = flyout.style.transform || "translateX(-50%)";
        flyout.style.willChange = "opacity, transform";
        flyout.style.transition =
          "opacity 180ms cubic-bezier(0.22, 1, 0.36, 1), transform 180ms cubic-bezier(0.22, 1, 0.36, 1)";

        requestAnimationFrame(() => {
          try {
            flyout.style.opacity = "0";
            flyout.style.transform = `${baseTransform} translateY(-6px)`;
          } catch (e) {}
        });

        setTimeout(cleanup, 220);
        return;
      } catch (e) {
        cleanup();
        return;
      }
    }

    cleanup();
  }

  window.addEventListener("dalia-open-settings", (e) => {
    const navItem =
      e.detail?.navItem ||
      document.querySelector(
        "lol-uikit-navigation-item.menu_item_Golden.Dalia"
      );
    if (navItem) {
      if (settingsPanel && document.getElementById(PANEL_ID)) {
        closeSettingsPanel();
      } else {
        createSettingsFlyout(navItem);
      }
    } else {
      log(
        "warn",
        "Could not find Golden Dalia nav item to position settings panel"
      );
    }
  });

  function injectCSS() {
    const existingStyle = document.getElementById("dalia-settings-panel-css");
    if (existingStyle) {
      existingStyle.remove();
    }

    const style = document.createElement("style");
    style.id = "dalia-settings-panel-css";
    style.textContent = getCSSRules();
    document.head.appendChild(style);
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
          log("error", `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`);
          _initializing = false;
          _retryCount = 0;
          return;
        }
        _retryCount++;
        requestAnimationFrame(() => {
          init().catch(err => {
            log("error", "Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
    } else {
      _initializing = true;

      if (!document || !document.head) {
        if (_retryCount >= MAX_RETRIES) {
          log("error", `Init failed: Maximum retry count (${MAX_RETRIES}) reached. Document still not ready.`);
          _initializing = false;
          _retryCount = 0;
          return;
        }
        _retryCount++;
        requestAnimationFrame(() => {
          init().catch(err => {
            log("error", "Init failed:", err);
            _initializing = false;
          });
        });
        return;
      }
    }
    try {
      bridge = await waitForBridge();

      injectCSS();

      bridge.subscribe("settings-data", handleSettingsData);
      bridge.subscribe("appear-offline", (payload) => handleAppearOffline(payload.enabled));
      bridge.subscribe("auto-accept", (payload) => handleAutoAccept(payload.enabled));
      bridge.subscribe("game-path-result", handlePathValidationResult);

      bridge.onReady(() => {
        updateProgramOptions();
        requestSettings();
      });
      bridge.onDisconnect(updateProgramOptions);

      log("info", "Settings panel plugin initialized");
      _initialized = true;
      _retryCount = 0;
    } catch (err) {
      log("error", "Init failed:", err);
      throw err;
    } finally {
      _initializing = false;
    }
  }

  if (typeof document === "undefined") {
    log("warn", "document unavailable; aborting");
    return;
  }

  if (document.readyState === "loading") {
    document.addEventListener(
      "DOMContentLoaded",
      () => {
        init().catch((err) => {
          log("error", "Init failed:", err);
        });
      },
      { once: true }
    );
  } else {
    init().catch((err) => {
      log("error", "Init failed:", err);
    });
  }
})();
