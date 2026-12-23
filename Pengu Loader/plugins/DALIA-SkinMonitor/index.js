console.log("[SkinMonitor] Plugin loaded");

const LOG_PREFIX = "[SkinMonitor]";
let skinSyncErrorLogged = false;
const STATE_EVENT = "lu-skin-monitor-state";
const SKIN_SELECTORS = [
  ".skin-name-text",
  ".skins-pane__skin-title",
  ".skin-name",
];
const POLL_INTERVAL_MS = 250;
const RETRY_BASE_MS = 1000;
const RETRY_MAX_MS = 30000;
let BRIDGE_PORT = 50000;
let BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
const BRIDGE_PORT_STORAGE_KEY = "dalia_bridge_port";
const DISCOVERY_START_PORT = 50000;
const DISCOVERY_END_PORT = 50099;

async function loadBridgePort({ legacy = true } = {}) {
  try {
    const cachedPort = localStorage.getItem(BRIDGE_PORT_STORAGE_KEY);
    if (cachedPort) {
      const port = parseInt(cachedPort, 10);
      if (!isNaN(port) && port > 0) {
        try {
          const response = await fetch(`http://127.0.0.1:${port}/bridge-port`, {
            signal: AbortSignal.timeout(50)
          });
          if (response.ok) {
            const portText = await response.text();
            const fetchedPort = parseInt(portText.trim(), 10);
            if (!isNaN(fetchedPort) && fetchedPort > 0) {
              BRIDGE_PORT = fetchedPort;
              BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
              console.log(`${LOG_PREFIX} Loaded bridge port from cache: ${BRIDGE_PORT}`);
              return true;
            }
          }
        } catch (e) {
        }
      }
    }

    try {
      const response = await fetch(`http://127.0.0.1:50000/bridge-port`, {
        signal: AbortSignal.timeout(50)
      });
      if (response.ok) {
        const portText = await response.text();
        const fetchedPort = parseInt(portText.trim(), 10);
        if (!isNaN(fetchedPort) && fetchedPort > 0) {
          BRIDGE_PORT = fetchedPort;
          BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
          localStorage.setItem(BRIDGE_PORT_STORAGE_KEY, String(BRIDGE_PORT));
          console.log(`${LOG_PREFIX} Loaded bridge port: ${BRIDGE_PORT}`);
          return true;
        }
      }
    } catch (e) {
    }

    try {
      const response = await fetch(`http://127.0.0.1:50001/bridge-port`, {
        signal: AbortSignal.timeout(50)
      });
      if (response.ok) {
        const portText = await response.text();
        const fetchedPort = parseInt(portText.trim(), 10);
        if (!isNaN(fetchedPort) && fetchedPort > 0) {
          BRIDGE_PORT = fetchedPort;
          BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
          localStorage.setItem(BRIDGE_PORT_STORAGE_KEY, String(BRIDGE_PORT));
          console.log(`${LOG_PREFIX} Loaded bridge port: ${BRIDGE_PORT}`);
          return true;
        }
      }
    } catch (e) {
    }

    const portPromises = [];
    for (let port = DISCOVERY_START_PORT; port <= DISCOVERY_END_PORT; port++) {
      portPromises.push(
        fetch(`http://127.0.0.1:${port}/bridge-port`, {
          signal: AbortSignal.timeout(100)
        })
          .then(response => {
            if (response.ok) {
              return response.text().then(portText => {
                const fetchedPort = parseInt(portText.trim(), 10);
                if (!isNaN(fetchedPort) && fetchedPort > 0) {
                  return { port: fetchedPort, sourcePort: port };
                }
                return null;
              });
            }
            return null;
          })
          .catch(() => null)
      );
    }

    const results = await Promise.allSettled(portPromises);
    for (const result of results) {
      if (result.status === 'fulfilled' && result.value) {
        BRIDGE_PORT = result.value.port;
        BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
        localStorage.setItem(BRIDGE_PORT_STORAGE_KEY, String(BRIDGE_PORT));
        console.log(`${LOG_PREFIX} Loaded bridge port: ${BRIDGE_PORT}`);
        return true;
      }
    }

    if (!legacy) return false;

    const legacyPromises = [];
    for (let port = DISCOVERY_START_PORT; port <= DISCOVERY_END_PORT; port++) {
      legacyPromises.push(
        fetch(`http://127.0.0.1:${port}/port`, {
          signal: AbortSignal.timeout(100)
        })
          .then(response => {
            if (response.ok) {
              return response.text().then(portText => {
                const fetchedPort = parseInt(portText.trim(), 10);
                if (!isNaN(fetchedPort) && fetchedPort > 0) {
                  return { port: fetchedPort, sourcePort: port };
                }
                return null;
              });
            }
            return null;
          })
          .catch(() => null)
      );
    }

    const legacyResults = await Promise.allSettled(legacyPromises);
    for (const result of legacyResults) {
      if (result.status === 'fulfilled' && result.value) {
        BRIDGE_PORT = result.value.port;
        BRIDGE_URL = `ws://127.0.0.1:${BRIDGE_PORT}`;
        localStorage.setItem(BRIDGE_PORT_STORAGE_KEY, String(BRIDGE_PORT));
        console.log(`${LOG_PREFIX} Loaded bridge port (legacy): ${BRIDGE_PORT}`);
        return true;
      }
    }

    console.warn(`${LOG_PREFIX} Failed to load bridge port, using default (50000)`);
    return false;
  } catch (e) {
    console.warn(`${LOG_PREFIX} Error loading bridge port:`, e);
    return false;
  }
}

let lastLoggedSkin = null;
let pollTimer = null;
let observer = null;
let bridgeSocket = null;
let bridgeReady = false;
let bridgeQueue = [];
let bridgeErrorLogged = false;
let bridgeSetupWarned = false;
let retryTimer = null;
let stopped = false;
let retryDelay = RETRY_BASE_MS;

const _subscribers = new Map();
const _readyCallbacks = new Set();
const _disconnectCallbacks = new Set();

function subscribe(type, cb) {
  if (!_subscribers.has(type)) _subscribers.set(type, new Set());
  _subscribers.get(type).add(cb);
}

function unsubscribe(type, cb) {
  const subs = _subscribers.get(type);
  if (subs) subs.delete(cb);
}

function onReady(cb) {
  _readyCallbacks.add(cb);
  if (bridgeReady) cb();
}

function onDisconnect(cb) {
  _disconnectCallbacks.add(cb);
}

function _notifySubscribers(data) {
  if (!data || !data.type) return;
  const subs = _subscribers.get(data.type);
  if (!subs) return;
  for (const cb of subs) {
    try { cb(data); } catch (e) {
      console.warn(`${LOG_PREFIX} Subscriber error for "${data.type}":`, e);
    }
  }
}

function _notifyReady() {
  for (const cb of _readyCallbacks) {
    try { cb(); } catch (e) {
      console.warn(`${LOG_PREFIX} onReady callback error:`, e);
    }
  }
}

function _notifyDisconnect() {
  for (const cb of _disconnectCallbacks) {
    try { cb(); } catch (e) {
      console.warn(`${LOG_PREFIX} onDisconnect callback error:`, e);
    }
  }
}

function sanitizeSkinName(name) {
  return String(name || "").trim();
}

function resyncSkinAfterConnect() {
  try {
    const current = readCurrentSkin();
    const name = current || lastLoggedSkin || null;
    if (!name) return;

    const cleanName = sanitizeSkinName(name);
    if (!cleanName) return;

    sendBridgePayload({
      type: "skin-sync",
      skin: cleanName,
      originalName: name,
      timestamp: Date.now(),
    });
  } catch (e) {
    if (!skinSyncErrorLogged) {
      skinSyncErrorLogged = true;
      console.warn(`${LOG_PREFIX} Could not send the hovered skin to Dalia:`, e);
    }
  }
}

function publishSkinState(payload) {
  const name = payload?.skinName || lastLoggedSkin || null;

  const detail = {
    name: name,
    skinId: Number.isFinite(payload?.skinId) ? payload.skinId : null,
    championId: Number.isFinite(payload?.championId)
      ? payload.championId
      : null,
    hasChromas: Boolean(payload?.hasChromas),
    updatedAt: Date.now(),
  };
  window.__daliaSkinState = detail;
  try {
    window.__daliaCurrentSkin = detail.name;
    if (name) lastLoggedSkin = name;
  } catch {
  }
  window.dispatchEvent(new CustomEvent(STATE_EVENT, { detail }));
}

function logHover(skinName) {
  const cleanName = sanitizeSkinName(skinName);

  if (cleanName !== skinName) {
    console.log(`${LOG_PREFIX} Sanitized skin name: '${skinName}' -> '${cleanName}'`);
  }

  console.log(`${LOG_PREFIX} Hovered skin: ${cleanName}`);
  sendBridgePayload({ skin: cleanName, originalName: skinName, timestamp: Date.now() });
}

function sendBridgePayload(obj) {
  try {
    const payload = JSON.stringify(obj);
    sendToBridge(payload);
  } catch (error) {
    console.warn(`${LOG_PREFIX} Failed to serialize bridge payload`, error);
  }
}

if (typeof window !== "undefined") {
  window.__daliaBridgeEmit = sendBridgePayload;
}

function sendToBridge(payload) {
  if (
    !bridgeSocket ||
    bridgeSocket.readyState === WebSocket.CLOSING ||
    bridgeSocket.readyState === WebSocket.CLOSED
  ) {
    bridgeQueue.push(payload);
    setupBridgeSocket();
    return;
  }

  if (bridgeSocket.readyState === WebSocket.CONNECTING) {
    bridgeQueue.push(payload);
    return;
  }

  try {
    bridgeSocket.send(payload);
  } catch (error) {
    console.warn(`${LOG_PREFIX} Bridge send failed`, error);
    bridgeQueue.push(payload);
    resetBridgeSocket();
  }
}

function setupBridgeSocket() {
  if (stopped) {
    return;
  }

  if (
    bridgeSocket &&
    (bridgeSocket.readyState === WebSocket.OPEN ||
      bridgeSocket.readyState === WebSocket.CONNECTING)
  ) {
    return;
  }

  try {
    bridgeSocket = new WebSocket(BRIDGE_URL);
  } catch (error) {
    if (!bridgeSetupWarned) {
      console.warn(`${LOG_PREFIX} Bridge socket setup failed`, error);
      bridgeSetupWarned = true;
    }
    scheduleBridgeRetry(true);
    return;
  }

  let opened = false;
  bridgeSocket.addEventListener("open", () => {
    opened = true;
    bridgeReady = true;
    bridgeSocket.send(JSON.stringify({
      type: "dalia-plugin-ready", plugin: "DALIA-SkinMonitor", protocol: 1,
    }));
    retryDelay = RETRY_BASE_MS;
    if (retryTimer) {
      clearTimeout(retryTimer);
      retryTimer = null;
    }
    flushBridgeQueue();
    resyncSkinAfterConnect();
    bridgeErrorLogged = false;
    bridgeSetupWarned = false;
    window.__daliaBridgeEmit = sendBridgePayload;
    _notifyReady();
  });

  bridgeSocket.addEventListener("message", (event) => {
    let data = null;
    try {
      data = JSON.parse(event.data);
    } catch (error) {
      console.log(`${LOG_PREFIX} Bridge message: ${event.data}`);
      return;
    }

    _notifySubscribers(data);

    if (data && data.type === "skin-state") {
      publishSkinState(data);
      return;
    }

    if (data && data.type === "phase-change" && data.phase === "Lobby") {
      lastLoggedSkin = null;
      console.log(`${LOG_PREFIX} Reset skin state for new game (Lobby phase)`);
      return;
    }

    console.log(`${LOG_PREFIX} Bridge message: ${event.data}`);
  });

  bridgeSocket.addEventListener("close", () => {
    bridgeReady = false;
    if (opened) _notifyDisconnect();
    scheduleBridgeRetry(!opened);
  });

  bridgeSocket.addEventListener("error", (error) => {
    if (!bridgeErrorLogged) {
      console.warn(`${LOG_PREFIX} Bridge socket error`, error);
      bridgeErrorLogged = true;
    }
    bridgeReady = false;
    scheduleBridgeRetry(!opened);
  });
}

function flushBridgeQueue() {
  if (!bridgeSocket || bridgeSocket.readyState !== WebSocket.OPEN) {
    return;
  }

  while (bridgeQueue.length) {
    const payload = bridgeQueue.shift();
    try {
      bridgeSocket.send(payload);
    } catch (error) {
      console.warn(`${LOG_PREFIX} Bridge flush failed`, error);
      bridgeQueue.unshift(payload);
      resetBridgeSocket();
      break;
    }
  }
}

function scheduleBridgeRetry(rediscoverPort = false) {
  if (bridgeReady || stopped) {
    return;
  }

  if (retryTimer) {
    return;
  }

  retryTimer = setTimeout(async () => {
    if (rediscoverPort) await loadBridgePort({ legacy: false });
    retryTimer = null;
    setupBridgeSocket();
  }, retryDelay);
  retryDelay = Math.min(retryDelay * 2, RETRY_MAX_MS);
}

function resetBridgeSocket() {
  if (bridgeSocket) {
    try {
      bridgeSocket.close();
    } catch (error) {
      console.warn(`${LOG_PREFIX} Bridge socket close failed`, error);
    }
  }

  bridgeSocket = null;
  bridgeReady = false;
}

function isVisible(element) {
  if (typeof element.offsetParent === "undefined") {
    return true;
  }
  return element.offsetParent !== null;
}

function readCurrentSkin() {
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

function reportSkinIfChanged() {
  const name = readCurrentSkin();
  if (!name || name === lastLoggedSkin) {
    return;
  }

  lastLoggedSkin = name;
  logHover(name);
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

const requestSkinReport = spaced(reportSkinIfChanged);

function attachObservers() {
  if (observer) {
    observer.disconnect();
  }

  observer = new MutationObserver(requestSkinReport);
  observer.observe(document.body, { childList: true, subtree: true });

  document.querySelectorAll("*").forEach((node) => {
    if (!node.shadowRoot || !(node.shadowRoot instanceof Node)) {
      return;
    }

    try {
      observer.observe(node.shadowRoot, { childList: true, subtree: true });
    } catch (error) {
      console.warn(`${LOG_PREFIX} Cannot observe shadowRoot`, error);
    }
  });

  if (!pollTimer) {
    pollTimer = setInterval(reportSkinIfChanged, POLL_INTERVAL_MS);
  }
}

let monitoring = false;

function startMonitoring() {
  if (monitoring) return;
  monitoring = true;
  console.log(`${LOG_PREFIX} Starting skin monitoring`);
  attachObservers();
  reportSkinIfChanged();
}

function stopMonitoring() {
  if (!monitoring) return;
  monitoring = false;
  console.log(`${LOG_PREFIX} Stopping skin monitoring (out-of-game phase)`);
  if (observer) {
    observer.disconnect();
    observer = null;
  }
  requestSkinReport.cancel();
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
  lastLoggedSkin = null;
}

function handlePhaseChange(data) {
  const phase = data && data.phase;
  if (!phase) return;
  if (phase === "InProgress") {
    stopMonitoring();
  } else {
    startMonitoring();
  }
}

function installFindMatchObserver() {
  try {
    const po = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.name && entry.name.includes("sfx-lobby-button-find-match-hover")) {
          console.log(`${LOG_PREFIX} Find-Match hover detected via PerformanceObserver`);
          sendBridgePayload({ type: "find-match-hover", timestamp: Date.now() });
        }
      }
    });
    po.observe({ type: "resource", buffered: false });
    console.log(`${LOG_PREFIX} Find-Match observer installed`);
  } catch (e) {
    console.warn(`${LOG_PREFIX} Failed to install Find-Match observer`, e);
  }
}

async function start() {
  if (!document.body) {
    console.log(`${LOG_PREFIX} Waiting for document.body...`);
    setTimeout(start, 250);
    return;
  }

  stopped = false;
  retryDelay = RETRY_BASE_MS;

  await loadBridgePort();

  if (typeof window !== "undefined") {
    window.__daliaBridge = Object.freeze({
      send: sendBridgePayload,
      subscribe,
      unsubscribe,
      onReady,
      onDisconnect,
      get port() { return BRIDGE_PORT; },
      get ready() { return bridgeReady; },
    });
  }

  installFindMatchObserver();
  setupBridgeSocket();
  subscribe("phase-change", handlePhaseChange);
  startMonitoring();
}

function stop() {
  stopped = true;

  if (retryTimer) {
    clearTimeout(retryTimer);
    retryTimer = null;
  }

  monitoring = false;

  if (observer) {
    observer.disconnect();
    observer = null;
  }

  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }

  if (bridgeSocket) {
    bridgeSocket.close();
    bridgeSocket = null;
  }
}

function whenReady(callback) {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", callback, { once: true });
    return;
  }

  callback();
}

whenReady(start);
window.addEventListener("pagehide", stop);
