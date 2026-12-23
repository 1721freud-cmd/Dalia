#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auto accept: accepts a found match one second after it shows up, unless the
player already answered it.
"""

import threading

from config import get_config_option, set_config_option
from utils.core.logging import get_logger

log = get_logger()

READY_CHECK = "/lol-matchmaking/v1/ready-check"
DELAY_S = 1.0


def _unanswered(check) -> bool:
    return isinstance(check, dict) and check.get("state") == "InProgress" and check.get("playerResponse") == "None"


class AutoAccept:
    def __init__(self, lcu):
        self.lcu = lcu
        self.enabled = (get_config_option("General", "auto_accept", "false") or "").lower() == "true"
        self._timer = None
        self._lock = threading.Lock()

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self.enabled:
            return
        self.enabled = enabled
        set_config_option("General", "auto_accept", "true" if enabled else "false")
        log.info(f"[MATCH] Auto accept {'on' if enabled else 'off'}")

    def on_ready_check(self, check) -> None:
        """The client published the found match: it does so again every second"""
        with self._lock:
            if not self.enabled or self._timer or not _unanswered(check):
                return
            self._timer = threading.Timer(DELAY_S, self._accept)
            self._timer.daemon = True
            self._timer.start()

    def _accept(self) -> None:
        try:
            # A second went by: the player may have answered, or turned this off
            if self.enabled and _unanswered(self.lcu.get(READY_CHECK, use_cache=False)):
                response = self.lcu.post(f"{READY_CHECK}/accept")
                if response is not None and response.ok:
                    log.info("[MATCH] Match accepted")
                else:
                    log.warning("[MATCH] The client did not accept the match")
        except Exception as e:  # noqa: BLE001
            log.warning(f"[MATCH] Could not accept the match: {e}")
        finally:
            with self._lock:
                self._timer = None
