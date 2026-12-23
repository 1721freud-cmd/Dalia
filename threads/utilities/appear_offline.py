#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Appear offline: keeps the player's chat status at "offline" while it is on.

The client sets the status again by itself (sign-in, queue, game), so what it
sets is watched and put back. Chat and lobbies stay connected. The Riot
Client shows the player to friends on its own: it is hidden along with League.
"""

import threading

from config import get_config_option, set_config_option
from threads.utilities import riot_client_presence
from utils.core.logging import get_logger

log = get_logger()

CHAT_ME = "/lol-chat/v1/me"
OFFLINE = "offline"
RECHECK_S = 10.0  # Should an event be missed
RETRY_S = 1.0  # Never fights the client faster than this
IN_GAME_PHASES = ("GameStart", "InProgress", "Reconnect")


class AppearOffline:
    """One background thread makes every change, so they never cross"""

    def __init__(self, lcu, state):
        self.lcu = lcu
        self.state = state
        self.enabled = (get_config_option("General", "appear_offline", "false") or "").lower() == "true"
        self._restore = False
        self._riot_client_failed = False
        self._wake = threading.Event()

    def start(self) -> None:
        self._wake.set()
        threading.Thread(target=self._run, name="AppearOffline", daemon=True).start()

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self.enabled:
            return
        self.enabled = enabled
        self._restore = not enabled
        set_config_option("General", "appear_offline", "true" if enabled else "false")
        log.info(f"[CHAT] Appear offline {'on' if enabled else 'off'}")
        self._wake.set()

    def on_status(self, me) -> None:
        """The client published the player's chat status"""
        if self.enabled and isinstance(me, dict) and me.get("availability") not in (None, "", OFFLINE):
            self._wake.set()

    def check(self) -> None:
        """Bring the client's status in line with the option"""
        if not self.lcu.ok:
            return
        if not self.enabled and not self._restore:
            return
        me = self.lcu.get(CHAT_ME, use_cache=False)
        if not isinstance(me, dict) or not me.get("availability"):
            return  # not signed in yet
        if self.enabled:
            if me["availability"] != OFFLINE:
                self._put(OFFLINE)
            self._show_riot_client(me, OFFLINE)
        else:
            in_game = getattr(self.state, "phase", None) in IN_GAME_PHASES
            shown = self._put("dnd" if in_game else "chat")
            if self._show_riot_client(me, "chat") and shown:
                self._restore = False

    def _put(self, availability: str) -> bool:
        response = self.lcu.put(CHAT_ME, {"availability": availability})
        done = response is not None and response.ok
        if not done:
            log.warning(f"[CHAT] The client refused the status {availability}")
        return done

    def _show_riot_client(self, me: dict, state: str) -> bool:
        done = riot_client_presence.set_state(me.get("puuid"), state)
        if not done and not self._riot_client_failed:
            log.warning(f"[CHAT] The Riot Client could not be shown as {state}")
        self._riot_client_failed = not done
        return done

    def _run(self) -> None:
        while not self.state.stop:
            self._wake.wait(RECHECK_S if self.enabled or self._restore else None)
            self._wake.clear()
            try:
                self.check()
            except Exception as e:  # noqa: BLE001 - the thread must outlive a client restart
                log.warning(f"[CHAT] Could not update the status: {e}")
            threading.Event().wait(RETRY_S)
