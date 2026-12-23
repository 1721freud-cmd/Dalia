import json
import time
import threading
from typing import Callable, Optional
from lcu import LCU, compute_locked
from state import SharedState
from utils.core.logging import get_logger, log_status
from config import (
    LCU_MONITOR_INTERVAL,
    LCU_MONITOR_INTERVAL_INGAME,
    LATE_LOCK_SKIN_CACHE_MAX_AGE_S,
)

log = get_logger()


class LCUMonitorThread(threading.Thread):
    def __init__(self, lcu: LCU, state: SharedState, language_callback: Callable[[str], None], ws_thread=None,
                 db=None, skin_scraper=None, injection_manager=None,
                 disconnect_callback: Optional[Callable[[], None]] = None,
                 reconnect_callback: Optional[Callable[[], None]] = None):
        super().__init__(daemon=True)
        self.lcu = lcu
        self.state = state
        self.language_callback = language_callback
        self.disconnect_callback = disconnect_callback
        self.reconnect_callback = reconnect_callback
        self.ws_thread = ws_thread
        self.db = db
        self.skin_scraper = skin_scraper
        self.injection_manager = injection_manager
        self.last_lcu_ok = False
        self.last_language = None
        self.waiting_for_connection = False
        self.ws_connected = False
        self._initial_ws_done = False
        self._lcu_reconnected = False
        self.language_initialized = False
        self.last_language_check = 0.0
        self.language_retry_count = 0
        self.max_language_retries = 5

    def run(self):
        while not self.state.stop:
            try:
                current_lcu_ok = self.lcu.ok
                current_ws_connected = self._is_ws_connected()
                
                if self.last_lcu_ok and not current_lcu_ok:
                    log.info("LCU connection lost - waiting for reconnection...")
                    self.waiting_for_connection = True
                    self.last_language = None
                    self.ws_connected = False
                    self.language_initialized = False
                    
                    if self.disconnect_callback:
                        self.disconnect_callback()
                
                elif not self.last_lcu_ok and current_lcu_ok:
                    if self.waiting_for_connection:
                        log.info("LCU reconnected - waiting for WebSocket...")
                        self.waiting_for_connection = False
                        self._lcu_reconnected = True

                elif current_lcu_ok and current_ws_connected and not self.ws_connected:
                    log.info("WebSocket connected - detecting language...")
                    self.ws_connected = True

                    if self._initial_ws_done and not self.state.stop:
                        from utils.integration import pengu_loader
                        threading.Thread(
                            target=pengu_loader.ensure_active_for_client,
                            name="PenguLoaderCheck",
                            daemon=True,
                        ).start()

                    time.sleep(1.0)

                    self._try_detect_language()

                    self._check_initial_champion_state()

                    if self._initial_ws_done and self._lcu_reconnected and self.reconnect_callback:
                        self._lcu_reconnected = False
                        try:
                            log.info("[LCU Monitor] Account swap detected - refreshing Dalia state...")
                            self.reconnect_callback()
                        except Exception as e:
                            log.warning(f"[LCU Monitor] Reconnection callback failed: {e}")
                    self._initial_ws_done = True
                
                elif current_lcu_ok and current_ws_connected and self.ws_connected and not self.language_initialized:
                    now = time.time()
                    if now - self.last_language_check >= 2.0:
                        log.info("Retrying language detection...")
                        self._try_detect_language()
                
                elif current_lcu_ok and current_ws_connected and self.ws_connected and self.language_initialized:
                    now = time.time()
                    if now - self.last_language_check >= 30.0 and getattr(self.state, "phase", None) != "InProgress":
                        self._check_language_change()

                elif not current_ws_connected and self.ws_connected:
                    self.ws_connected = False

                elif not current_lcu_ok and self.waiting_for_connection:
                    self.lcu.refresh_if_needed()

                if current_lcu_ok and current_ws_connected:
                    self._maybe_recover_locked_champ_select_state()

                self.last_lcu_ok = current_lcu_ok

            except Exception as e:
                log.debug(f"LCU monitor error: {e}")

            if getattr(self.state, "phase", None) == "InProgress":
                time.sleep(LCU_MONITOR_INTERVAL_INGAME)
            else:
                time.sleep(LCU_MONITOR_INTERVAL)

    def _try_detect_language(self):
        self.last_language_check = time.time()

        try:
            log.info("[LCU] Detecting client language...")
            new_language = self.lcu.client_language
            if new_language:
                if new_language != self.last_language:
                    log.info(f"[LCU] Language detected: {new_language}")
                else:
                    log.info(f"[LCU] Language confirmed: {new_language}")

                self.language_retry_count = 0

                if self.db:
                    log.info(f"[LCU] Updating database for language: {new_language}")
                    self.db.update_language(new_language)

                self.last_language = new_language
                self.language_initialized = True
                if self.language_callback:
                    self.language_callback(new_language)
            else:
                self.language_retry_count += 1
                log.warning(f"[LCU] Failed to get LCU language - client returned None (attempt {self.language_retry_count}/{self.max_language_retries})")

                if self.language_retry_count >= self.max_language_retries:
                    log.warning("[LCU] Language detection unavailable after max retries - proceeding without it")
                    self.language_initialized = True
                    self.language_retry_count = 0
        except Exception as e:
            log.warning(f"[LCU] Failed to get LCU language: {e}")
    
    def _check_language_change(self):
        self.last_language_check = time.time()
        
        try:
            current_language = self.lcu.client_language
            if current_language and current_language != self.last_language:
                log.info(f"[LCU] Language changed during session: {self.last_language} → {current_language}")
                
                if self.db:
                    log.info(f"[LCU] Updating database for language change: {current_language}")
                    self.db.update_language(current_language)
                
                self.last_language = current_language
                if self.language_callback:
                    self.language_callback(current_language)
        except Exception as e:
            log.debug(f"[LCU] Error checking language change: {e}")
    
    def _check_initial_champion_state(self):
        try:
            phase = self.lcu.phase if self.lcu.ok else None
            if phase != "ChampSelect":
                return
            
            sess = self.lcu.session or {}
            if not sess:
                return
            
            my_cell = sess.get("localPlayerCellId")
            if my_cell is None:
                return
            self.state.local_cell_id = my_cell
            
            locked_champions = compute_locked(sess)
            
            if my_cell in locked_champions:
                locked_champ_id = locked_champions[my_cell]
                
                if self._needs_late_lock_bootstrap(locked_champ_id):
                    self._bootstrap_late_locked_champion(
                        locked_champ_id=locked_champ_id,
                        locked_champions=locked_champions,
                    )
        except Exception as e:
            log.debug(f"Error checking initial champion state: {e}")

    def _maybe_recover_locked_champ_select_state(self) -> None:
        try:
            if getattr(self.state, "phase", None) != "ChampSelect":
                return

            if self.state.own_champion_locked and self.state.locked_champ_id is not None:
                return

            self._check_initial_champion_state()
        except Exception as e:
            log.debug(f"[init-state] Error retrying late lock recovery: {e}")

    def _needs_late_lock_bootstrap(self, locked_champ_id: int) -> bool:
        return (
            self.state.locked_champ_id != locked_champ_id
            or not self.state.own_champion_locked
        )

    def _bootstrap_late_locked_champion(self, locked_champ_id: int, locked_champions: dict) -> None:
        champ_name = f"champ_{locked_champ_id}"
        log_status(
            log,
            "Initial state: Champion already locked",
            f"{champ_name} (ID: {locked_champ_id})",
            "",
        )

        self.state.phase = "ChampSelect"
        self.state.locked_champ_id = locked_champ_id
        self.state.locked_champ_timestamp = time.time()
        self.state.own_champion_locked = True
        self.state.locks_by_cell = dict(locked_champions)

        self.state.historic_mode_active = False
        self.state.historic_skin_id = None
        self.state.historic_first_detection_done = False
        log.debug("[init-state] Reset historic mode state for initial champion lock")

        self._broadcast_historic_reset()
        self._scrape_locked_champion_skins(locked_champ_id)
        self._notify_injection_manager(champ_name, locked_champ_id)
        self._sync_ui_for_late_lock()

        log.info(
            f"[init-state] App will start after initialization (champion: {champ_name})"
        )

    def _broadcast_historic_reset(self) -> None:
        ui_thread = getattr(self.state, "ui_skin_thread", None)
        if not ui_thread:
            return
        try:
            ui_thread._broadcast_historic_state()
        except Exception as e:
            log.debug(f"[init-state] Failed to broadcast historic state reset: {e}")

    def _scrape_locked_champion_skins(self, locked_champ_id: int) -> None:
        if not self.skin_scraper:
            return
        try:
            self.skin_scraper.scrape_champion_skins(locked_champ_id)
        except Exception as e:
            log.debug(f"[init-state] Failed to scrape champion skins: {e}")

    def _notify_injection_manager(self, champ_name: str, locked_champ_id: int) -> None:
        if not self.injection_manager:
            return
        try:
            self.injection_manager.on_champion_locked(
                champ_name,
                locked_champ_id,
                self.state.owned_skin_ids,
            )
        except Exception as e:
            log.debug(f"[init-state] Failed to notify injection manager: {e}")

    def _sync_ui_for_late_lock(self) -> None:
        ui_thread = getattr(self.state, "ui_skin_thread", None)
        if not ui_thread:
            return

        try:
            ui_thread._broadcast_phase_change("ChampSelect")
        except Exception as e:
            log.debug(f"[init-state] Failed to broadcast ChampSelect phase: {e}")

        try:
            ui_thread._broadcast_champion_locked(True)
        except Exception as e:
            log.debug(f"[init-state] Failed to broadcast champion lock state: {e}")

        self._replay_cached_skin_name(ui_thread)

    def _is_locked_champion_skin(self, skin_name: str) -> bool:
        if not self.skin_scraper:
            return False
        try:
            match = self.skin_scraper.find_skin_by_text(skin_name)
        except Exception as e:
            log.debug(f"[init-state] Could not match cached skin '{skin_name}': {e}")
            return False
        return bool(match) and match[2] >= 1.0

    def _replay_cached_skin_name(self, ui_thread) -> None:
        cached_skin_name = (getattr(self.state, "ui_last_text", "") or "").strip()
        if not cached_skin_name:
            return

        locked_champ_id = getattr(self.state, "locked_champ_id", None)
        cached_champ_id = getattr(self.state, "ui_last_text_champion_id", None)
        cached_generation = getattr(self.state, "ui_last_text_generation", -1)
        current_generation = getattr(self.state, "champ_select_generation", 0)
        cached_timestamp = getattr(self.state, "ui_last_text_timestamp", 0.0)

        if locked_champ_id is None:
            log.debug("[init-state] Ignoring cached skin replay without a locked champion")
            return

        if cached_champ_id is None and not self._is_locked_champion_skin(cached_skin_name):
            log.warning(
                "[init-state] Discarding cached skin '%s': not a skin of the locked champion %s",
                cached_skin_name,
                locked_champ_id,
            )
            return

        if cached_champ_id is not None and cached_champ_id != locked_champ_id:
            log.warning(
                "[init-state] Discarding cached skin '%s': champion mismatch "
                "(cached=%s, locked=%s)",
                cached_skin_name,
                cached_champ_id,
                locked_champ_id,
            )
            return

        if cached_generation != current_generation:
            log.warning(
                "[init-state] Discarding cached skin '%s': ChampSelect generation mismatch "
                "(cached=%s, current=%s)",
                cached_skin_name,
                cached_generation,
                current_generation,
            )
            return

        if not cached_timestamp or time.monotonic() - cached_timestamp > LATE_LOCK_SKIN_CACHE_MAX_AGE_S:
            log.warning(
                "[init-state] Discarding stale cached skin '%s' before late-lock replay",
                cached_skin_name,
            )
            return

        try:
            log.info(
                "[init-state] Replaying cached skin after late lock bootstrap: '%s'",
                cached_skin_name,
            )
            ui_thread.message_handler.handle_message(json.dumps({
                "skin": cached_skin_name,
                "originalName": cached_skin_name,
                "timestamp": int(time.time() * 1000),
            }))
        except Exception as e:
            log.debug(f"[init-state] Failed to replay cached skin state: {e}")
    
    def _is_ws_connected(self) -> bool:
        if not self.ws_thread:
            return True
        
        return getattr(self.ws_thread, 'is_connected', False)
