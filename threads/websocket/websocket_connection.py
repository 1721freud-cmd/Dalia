import base64
import json
import logging
import os
import random
import ssl
import threading
import time
from typing import Optional, Callable

import websocket

from config import (
    WS_PING_INTERVAL_DEFAULT,
    WS_PING_TIMEOUT_DEFAULT,
    WS_RECONNECT_DELAY,
    WS_RECONNECT_FAST_ATTEMPTS,
    WS_RECONNECT_MAX_DELAY,
    WS_RECONNECT_JITTER,
)
from lcu import LCU
from state import SharedState
from utils.core.logging import get_logger
from utils.system.folder_watch import CHANGED, FolderWatch

log = get_logger()

EVENTS = (
    "OnJsonApiEvent_lol-gameflow_v1_gameflow-phase",
    "OnJsonApiEvent_lol-champ-select_v1_hovered-champion-id",
    "OnJsonApiEvent_lol-champ-select_v1_session",
    "OnJsonApiEvent_lol-chat_v1_me",
    "OnJsonApiEvent_lol-matchmaking_v1_ready-check",
)

logging.getLogger("websocket").setLevel(logging.WARNING)


class WebSocketConnection:
    def __init__(
        self,
        lcu: LCU,
        state: SharedState,
        ping_interval: int = WS_PING_INTERVAL_DEFAULT,
        ping_timeout: int = WS_PING_TIMEOUT_DEFAULT,
        on_open: Optional[Callable] = None,
        on_message: Optional[Callable] = None,
        on_error: Optional[Callable] = None,
        on_close: Optional[Callable] = None,
        app_status_callback: Optional[Callable] = None,
    ):
        self.lcu = lcu
        self.state = state
        self.ping_interval = ping_interval
        self.ping_timeout = ping_timeout
        self.on_open = on_open
        self.on_message = on_message
        self.on_error = on_error
        self.on_close = on_close
        self.app_status_callback = app_status_callback
        
        self.ws = None
        self.is_connected = False
        self._stop_event = threading.Event()
        self._retry_attempt = 0
        self._client_watch = FolderWatch()
        self._client_wait_attempt = 0
        self._last_error = None
        self._warned_retry_reason: Optional[str] = None
    
    def run(self):
        if websocket is None:
            return

        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            os.environ.pop(k, None)

        while not self.state.stop and not self._stop_event.is_set():
            self.lcu.refresh_if_needed()
            credentials = self.lcu.websocket_credentials()
            if credentials is None:
                if self._wait_for_client():
                    break
                continue
            self._client_wait_attempt = 0

            port, password = credentials
            url = f"wss://127.0.0.1:{port}/"
            origin = f"https://127.0.0.1:{port}"
            token = base64.b64encode(f"riot:{password}".encode("utf-8")).decode("ascii")
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE

            try:
                self.ws = websocket.WebSocketApp(
                    url,
                    header=[f"Authorization: Basic {token}"],
                    subprotocols=["wamp"],
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
                self.ws.run_forever(
                    origin=origin,
                    sslopt={"context": ctx},
                    http_proxy_host=None,
                    http_proxy_port=None,
                    ping_interval=self.ping_interval,
                    ping_timeout=self.ping_timeout,
                )
            except Exception as e:
                log.debug(f"[ws] exception: {e}")
            finally:
                self.is_connected = False
                self.ws = None

            if self.state.stop or self._stop_event.is_set():
                break

            reason = f"LCU WebSocket unavailable on port {port}"
            if self._last_error is not None:
                reason += f" ({self._last_error})"
                self._last_error = None
            if self._wait_before_retry(reason):
                break

        if self.ws:
            try:
                self.ws.close()
                log.debug("[ws] WebSocket closed on thread exit")
            except Exception:
                pass

    def _on_open(self, ws):
        from utils.core.logging import log_status
        
        separator = "=" * 80
        log.info(separator)
        log.info("WEBSOCKET CONNECTED")
        log.info("   Status: Active")
        log.info(separator)
        
        self.is_connected = True
        self._retry_attempt = 0
        self._warned_retry_reason = None
        
        if self.app_status_callback:
            self.app_status_callback()
        
        try:
            for event in EVENTS:
                ws.send(json.dumps([5, event]))
        except Exception as e:
            log.debug(f"WebSocket: Subscribe error: {e}")
    
    def _on_message(self, ws, msg):
        if self.on_message:
            self.on_message(ws, msg)
    
    def _on_error(self, ws, err):
        self.is_connected = False
        self._last_error = err
        log.debug(f"WebSocket: Error: {err}")
        if self.on_error:
            self.on_error(ws, err)
    
    def _on_close(self, ws, status, msg):
        separator = "=" * 80
        log.info(separator)
        log.info("WEBSOCKET DISCONNECTED")
        log.info(f"   Status Code: {status}")
        log.info(f"   Message: {msg}")
        log.info(separator)
        
        self.is_connected = False
        
        if self.app_status_callback:
            self.app_status_callback()
        
        if self.on_close:
            self.on_close(ws, status, msg)
    
    def stop(self):
        self._stop_event.set()
        self._client_watch.wake()
        if self.ws:
            try:
                self.ws.close()
                log.debug("[ws] WebSocket close requested")
            except Exception:
                pass

    def _wait_for_client(self) -> bool:
        self._retry_attempt = 0
        reason = "LCU lockfile is not ready"
        if reason != self._warned_retry_reason:
            self._warned_retry_reason = reason
            log.warning("[WS] %s; waiting for the client", reason)

        def started() -> bool:
            self.lcu.refresh_if_needed(force=True)
            return self.lcu.websocket_credentials() is not None

        looked = time.monotonic()
        woke = self._client_watch.wait(self.lcu.lockfile_folders(), WS_RECONNECT_MAX_DELAY, started)
        if woke is None:
            self._client_wait_attempt += 1
            delay = min(WS_RECONNECT_MAX_DELAY, WS_RECONNECT_DELAY * (2 ** min(self._client_wait_attempt - 1, 6)))
            return self._stop_event.wait(delay) or self.state.stop
        if woke == CHANGED:
            rest = WS_RECONNECT_DELAY - (time.monotonic() - looked)
            if rest > 0 and self._stop_event.wait(rest):
                return True
        return self._stop_event.is_set() or self.state.stop

    def _wait_before_retry(self, reason: str) -> bool:
        self._retry_attempt += 1
        slow_attempts = max(0, self._retry_attempt - WS_RECONNECT_FAST_ATTEMPTS)
        base_delay = min(
            WS_RECONNECT_MAX_DELAY,
            WS_RECONNECT_DELAY * (2 ** min(slow_attempts, 6)),
        )
        jitter = random.uniform(0.0, base_delay * WS_RECONNECT_JITTER)
        delay = min(WS_RECONNECT_MAX_DELAY, base_delay + jitter)
        log_retry = log.debug if reason == self._warned_retry_reason else log.warning
        self._warned_retry_reason = reason
        log_retry(
            "[WS] %s; retrying in %.1fs (attempt %d)",
            reason,
            delay,
            self._retry_attempt,
        )
        return self._stop_event.wait(delay) or self.state.stop
