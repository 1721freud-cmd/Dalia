import json
import logging
from typing import Optional

from config import INTERESTING_PHASES
from lcu import LCU, compute_locked
from state import SharedState
from utils.core.logging import get_logger, log_status, log_event
from injection.config.base_skin_tracker import (
    on_skin_confirmed as _on_skin_confirmed,
    on_champ_select_exit as _on_champ_select_exit,
)

log = get_logger()

class WebSocketEventHandler:
    def __init__(
        self,
        lcu: LCU,
        state: SharedState,
        champion_lock_handler=None,
        game_mode_detector=None,
        timer_manager=None,
        injection_manager=None,
        swiftplay_handler=None,
    ):
        self.lcu = lcu
        self.state = state
        self.champion_lock_handler = champion_lock_handler
        self.game_mode_detector = game_mode_detector
        self.timer_manager = timer_manager
        self.injection_manager = injection_manager
        self.swiftplay_handler = swiftplay_handler
        self._ws_last_phase = None
        self._last_error = None
    
    def handle_message(self, ws, msg):
        try:
            data = json.loads(msg)
        except (TypeError, ValueError) as e:
            log.debug(f"[WS] Ignoring non-JSON LCU message: {e}")
            return

        payload = None
        if isinstance(data, list) and len(data) >= 3:
            if data[0] == 8 and isinstance(data[2], dict):
                payload = data[2]
        elif isinstance(data, dict) and "uri" in data:
            payload = data
        if payload is None:
            return

        try:
            self.handle_api_event(payload)
        except Exception as e:
            key = (payload.get("uri"), repr(e))
            if key != self._last_error:
                self._last_error = key
                log.exception(f"[WS] Failed to handle LCU event {payload.get('uri')}: {e}")
    
    def handle_api_event(self, payload: dict):
        uri = payload.get("uri")
        if not uri:
            return
        
        if uri == "/lol-gameflow/v1/gameflow-phase":
            self._handle_phase_event(payload)
        elif uri == "/lol-champ-select/v1/hovered-champion-id":
            self._handle_hovered_champion_event(payload)
        elif uri == "/lol-champ-select/v1/session":
            self._handle_session_event(payload)
        elif uri == "/lol-chat/v1/me":
            offline = getattr(self.state, "appear_offline", None)
            if offline:
                offline.on_status(payload.get("data"))
        elif uri == "/lol-matchmaking/v1/ready-check":
            auto_accept = getattr(self.state, "auto_accept", None)
            if auto_accept:
                auto_accept.on_ready_check(payload.get("data"))
    
    def _handle_phase_event(self, payload: dict):
        ph = payload.get("data")
        if isinstance(ph, str) and ph != self._ws_last_phase and ph is not None:
            if ph in INTERESTING_PHASES:
                log_status(log, "Phase", ph, "")
            prev_phase = self._ws_last_phase
            self._ws_last_phase = ph
            self.state.phase = ph
            from threads.handlers.champ_select_reset import note_phase_for_reset
            note_phase_for_reset(self.state, ph)

            if prev_phase == "ChampSelect" and ph != "ChampSelect":
                try:
                    _on_champ_select_exit()
                except Exception as e:
                    log.debug(f"[WS] Could not record the pending base skin timeout: {e}")
            
            if ph == "ChampSelect":
                if self.game_mode_detector:
                    self.game_mode_detector.detect_game_mode()
                
                if self.injection_manager:
                    try:
                        new_threshold = self.injection_manager.refresh_injection_threshold()
                        log.info(f"[WS] Injection threshold refreshed for ChampSelect: {new_threshold:.2f}s")
                    except Exception as exc:
                        log.warning(f"[WS] Failed to refresh injection threshold in ChampSelect: {exc}")
                
                if self.state.is_swiftplay_mode:
                    log.debug("[WS] ChampSelect in Swiftplay mode - skipping normal reset")
                    if self.state.swiftplay_extracted_mods and self.swiftplay_handler:
                        import threading
                        log.info("[WS] Triggering Swiftplay injection from WebSocket handler")
                        threading.Thread(
                            target=self.swiftplay_handler.run_swiftplay_injection,
                            daemon=True,
                            name="SwiftplayInjection-WS",
                        ).start()
                else:
                    self._handle_champ_select_entry()
            
            elif ph == "FINALIZATION":
                log_event(log, "Entering FINALIZATION phase", "")
            
            elif ph == "InProgress":
                self._handle_in_progress_entry()
            
            else:
                self._handle_phase_exit()
    
    def _handle_champ_select_entry(self):
        from threads.handlers.champ_select_reset import perform_champ_select_reset
        perform_champ_select_reset(self.state, self.lcu)
        return

        log_event(log, "Entering ChampSelect - resetting state for new game", "")
        
        self.state.last_hovered_skin_key = None
        self.state.last_hovered_skin_id = None
        self.state.last_hovered_skin_slug = None
        self.state.ui_last_text = None
        self.state.ui_skin_id = None
        
        self.state.selected_skin_id = None
        self.state.owned_skin_ids.clear()
        self.state.last_hover_written = False
        
        self.state.injection_completed = False
        self.state.loadout_countdown_active = False
        
        self.state.locked_champ_id = None
        self.state.locked_champ_timestamp = 0.0
        self.state.own_champion_locked = False
        
        try:
            if self.state and hasattr(self.state, 'ui_skin_thread') and self.state.ui_skin_thread:
                self.state.ui_skin_thread._broadcast_champion_locked(False)
        except Exception as e:
            log.debug(f"[ws] Failed to broadcast champion unlock state: {e}")
        
        self.state.random_skin_name = None
        self.state.random_skin_id = None
        self.state.random_mode_active = False
        
        self.state.historic_mode_active = False
        self.state.historic_skin_id = None
        self.state.historic_first_detection_done = False

        self.state.selected_custom_mod = None
        
        if self.champion_lock_handler:
            self.champion_lock_handler.last_locked_champion_id = None
        self.state.champion_exchange_triggered = False
        
        self.state.reset_skin_notification = True
        try:
            self.state.processed_action_ids.clear()
        except Exception:
            self.state.processed_action_ids = set()
        
        try:
            from ui.core.user_interface import get_user_interface
            user_interface = get_user_interface(self.state, None)
            user_interface.reset_skin_state()
            user_interface._force_reinitialize = True
            user_interface.request_ui_initialization()
            log_event(log, "UI reinitialization requested for ChampSelect", "")
        except Exception as e:
            log.warning(f"Failed to request UI initialization for ChampSelect: {e}")
        
        try:
            owned_skins = self.lcu.owned_skins()
            log.debug(f"[WS] Raw owned skins response: {owned_skins}")
            if owned_skins and isinstance(owned_skins, list):
                self.state.owned_skin_ids = set(owned_skins)
                log.info(f"[WS] Loaded {len(self.state.owned_skin_ids)} owned skins from inventory")
            else:
                log.warning(f"[WS] Failed to fetch owned skins from LCU - no data returned (response: {owned_skins})")
        except Exception as e:
            log.warning(f"[WS] Error fetching owned skins: {e}")
        
        log.debug("[WS] State reset complete - ready for new champion select")
    
    def _handle_in_progress_entry(self):
        from utils.core.logging import log_section
        
        if self.state.last_hovered_skin_key:
            log_section(log, f"Game Starting - Last Detected Skin: {self.state.last_hovered_skin_key.upper()}", "", {
                "Champion": self.state.last_hovered_skin_slug,
                "SkinID": self.state.last_hovered_skin_id
            })
        else:
            log_event(log, "No hovered skin detected", "ℹ️")
    
    def _handle_phase_exit(self):
        self.state.hovered_champ_id = None
        self.state.players_visible = 0
        self.state.locks_by_cell.clear()
        self.state.all_locked_announced = False
        self.state.loadout_countdown_active = False
    
    def _handle_hovered_champion_event(self, payload: dict):
        cid = payload.get("data")
        try:
            cid = int(cid) if cid is not None else None
        except Exception:
            cid = None
        
        if cid and cid != self.state.hovered_champ_id:
            nm = f"champ_{cid}"
            log_status(log, "Champion hovered", f"{nm} (ID: {cid})", "👆")
            self.state.hovered_champ_id = cid
    
    def _handle_session_event(self, payload: dict):
        sess = payload.get("data") or {}
        self.state.local_cell_id = sess.get("localPlayerCellId", self.state.local_cell_id)
        
        if self.state.local_cell_id is not None:
            my_team = sess.get("myTeam") or []
            for player in my_team:
                if player.get("cellId") == self.state.local_cell_id:
                    selected_skin = player.get("selectedSkinId")
                    if selected_skin is not None:
                        skin_int = int(selected_skin)
                        self.state.selected_skin_id = skin_int
                        try:
                            _on_skin_confirmed(skin_int)
                        except Exception as e:
                            log.debug(f"[WS] Could not record the base skin confirmation: {e}")
                    break
        
        seen = set()
        for side in (sess.get("myTeam") or [], sess.get("theirTeam") or []):
            for p in side or []:
                cid = p.get("cellId")
                if cid is not None:
                    seen.add(int(cid))
        if not seen:
            for rnd in (sess.get("actions") or []):
                for a in rnd or []:
                    cid = a.get("actorCellId")
                    if cid is not None:
                        seen.add(int(cid))
        
        count_visible = len(seen)
        if count_visible != self.state.players_visible and count_visible > 0:
            self.state.players_visible = count_visible
            log_status(log, "Players", count_visible, "")
        
        if self.champion_lock_handler:
            self.champion_lock_handler.handle_session_locks(sess)
        
        if self.timer_manager:
            self.timer_manager.maybe_start_timer(sess)
