import asyncio
import json
import logging
import time
from typing import Optional

from utils.core.utilities import get_champion_id_from_skin_id, is_chroma_id

log = logging.getLogger(__name__)

SPECIAL_BASE_SKIN_IDS = {
    99007,
    145070,
    103085,
}
SPECIAL_CHROMA_SKIN_IDS = {
    145071,
    100001,
    103086,
    103087,
    88888,
}


class Broadcaster:
    def __init__(self, websocket_server, shared_state, skin_mapping, skin_scraper=None):
        self.websocket_server = websocket_server
        self.shared_state = shared_state
        self.skin_scraper = skin_scraper
        self.skin_mapping = skin_mapping;
    
    def broadcast_skin_state(self, skin_name: str, skin_id: Optional[int]) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        champion_id = (
            get_champion_id_from_skin_id(skin_id)
            if skin_id is not None
            else None
        )
        has_chromas = self._skin_has_chromas(skin_id)
        payload = {
            "type": "skin-state",
            "skinName": skin_name,
            "skinId": skin_id,
            "championId": champion_id,
            "hasChromas": has_chromas,
        }
        log.info(
            "[SkinMonitor] Skin state → name='%s' id=%s champion=%s hasChromas=%s",
            skin_name,
            skin_id,
            champion_id,
            has_chromas,
        )
        self._send_message(json.dumps(payload))
    
    def broadcast_chroma_state(self) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        from ui.chroma.panel import get_chroma_panel
        panel = get_chroma_panel(state=self.shared_state)
        
        if panel:
            with panel.lock:
                selected_chroma_id = panel.current_selected_chroma_id
                chroma_color = panel.current_chroma_color
                chroma_colors = panel.current_chroma_colors
                current_skin_id = panel.current_skin_id
        else:
            selected_chroma_id = self.shared_state.selected_chroma_id
            chroma_color = None
            chroma_colors = None
            current_skin_id = None
        
        payload = {
            "type": "chroma-state",
            "selectedChromaId": selected_chroma_id,
            "chromaColor": chroma_color,
            "chromaColors": chroma_colors,
            "currentSkinId": current_skin_id,
            "timestamp": int(time.time() * 1000),
        }
        
        log.debug(
            "[SkinMonitor] Broadcasting chroma state → selectedChromaId=%s chromaColor=%s",
            selected_chroma_id,
            chroma_color,
        )
        
        self._send_message(json.dumps(payload))
    
    def broadcast_historic_state(self) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        historic_mode_active = getattr(self.shared_state, 'historic_mode_active', False)
        historic_skin_id = getattr(self.shared_state, 'historic_skin_id', None)
        locked_champ_id = getattr(self.shared_state, 'locked_champ_id', None)
        historic_entry_available = bool(historic_mode_active)
        historic_base_skin_id = (
            int(locked_champ_id) * 1000
            if historic_entry_available and locked_champ_id is not None
            else None
        )
        skin_name = None
        if historic_skin_id is not None:
            from utils.core.historic import is_custom_mod_path
            if is_custom_mod_path(historic_skin_id):
                try:
                    from pathlib import Path
                    from injection.mods.storage import ModStorageService
                    from utils.core.historic import get_custom_mod_path

                    custom_path = get_custom_mod_path(historic_skin_id)
                    storage = ModStorageService()
                    for entry in storage.list_mods_for_champion(int(locked_champ_id)):
                        relative_path = str(
                            entry.path.relative_to(storage.mods_root)
                        ).replace(chr(92), "/")
                        if relative_path.casefold() == str(custom_path).casefold():
                            skin_name = entry.mod_name
                            break
                    if skin_name is None:
                        skin_name = Path(str(custom_path)).name
                except Exception as e:
                    log.debug(f"[SkinMonitor] Could not resolve the Historic custom mod name: {e}")
                    skin_name = None
            else:
                chroma_id_map = None
                if self.skin_scraper and self.skin_scraper.cache:
                    chroma_id_map = getattr(self.skin_scraper.cache, "chroma_id_map", None)
                
                if is_chroma_id(historic_skin_id, chroma_id_map):
                    if chroma_id_map and historic_skin_id in chroma_id_map:
                        chroma_info = chroma_id_map[historic_skin_id]
                        chroma_name = chroma_info.get('name', '')
                        skin_name = chroma_name if chroma_name else None
                    else:
                        skin_name = self.skin_mapping.find_skin_name_by_skin_id(historic_skin_id)
                else:
                    skin_name = self.skin_mapping.find_skin_name_by_skin_id(historic_skin_id)
        
        payload = {
            "type": "historic-state",
            "active": historic_mode_active,
            "historicSkinId": historic_skin_id,
            "historicSkinName": skin_name,
            "historicEntryAvailable": historic_entry_available,
            "historicBaseSkinId": historic_base_skin_id,
            "timestamp": int(time.time() * 1000),
        }
        
        log.debug(
            "[SkinMonitor] Broadcasting historic state → active=%s historicSkinId=%s historicSkinName=%s",
            historic_mode_active,
            historic_skin_id,
            skin_name,
        )
        
        self._send_message(json.dumps(payload))
    
    def broadcast_custom_mod_state(self) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return

        selected_custom_mod = getattr(self.shared_state, 'selected_custom_mod', None)
        active = selected_custom_mod is not None
        mod_name = selected_custom_mod.get("mod_name") if selected_custom_mod else None
        raw_display_name = selected_custom_mod.get("display_name") if selected_custom_mod else None
        display_name = (
            raw_display_name.strip()
            if isinstance(raw_display_name, str) and raw_display_name.strip()
            else None
        )
        skin_id = selected_custom_mod.get("skin_id") if selected_custom_mod else None
        champion_id = selected_custom_mod.get("champion_id") if selected_custom_mod else None
        relative_path = selected_custom_mod.get("relative_path") if selected_custom_mod else None
        target_skin_ids = selected_custom_mod.get("target_skin_ids", []) if selected_custom_mod else []
        try:
            target_skin_ids = sorted({int(value) for value in target_skin_ids if int(value) > 0})
        except (TypeError, ValueError):
            target_skin_ids = []
        payload = {
            "type": "custom-mod-state",
            "active": active,
            "modName": mod_name,
            "displayName": display_name,
            "skinId": skin_id,
            "championId": champion_id,
            "relativePath": relative_path,
            "targetSkinIds": target_skin_ids,
            "timestamp": int(time.time() * 1000),
        }

        log.debug(
            "[SkinMonitor] Broadcasting custom mod state → active=%s modName=%s",
            active,
            mod_name,
        )

        self._send_message(json.dumps(payload))

    def broadcast_phase_change(self, phase: str) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        game_mode = getattr(self.shared_state, "current_game_mode", None)
        map_id = getattr(self.shared_state, "current_map_id", None)
        queue_id = getattr(self.shared_state, "current_queue_id", None)
        
        payload = {
            "type": "phase-change",
            "phase": phase,
            "gameMode": game_mode,
            "mapId": map_id,
            "queueId": queue_id,
            "timestamp": int(time.time() * 1000),
        }
        
        log.debug(
            "[SkinMonitor] Broadcasting phase change → phase=%s, gameMode=%s, mapId=%s, queueId=%s",
            phase,
            game_mode,
            map_id,
            queue_id,
        )
        
        self._send_message(json.dumps(payload))
    
    def broadcast_champion_locked(self, locked: bool) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        payload = {
            "type": "champion-locked",
            "locked": locked,
            "timestamp": int(time.time() * 1000),
        }
        
        log.debug(
            "[SkinMonitor] Broadcasting champion lock state → locked=%s",
            locked,
        )
        
        self._send_message(json.dumps(payload))
    
    def broadcast_random_mode_state(self) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return
        
        random_mode_active = getattr(self.shared_state, 'random_mode_active', False)
        random_skin_id = getattr(self.shared_state, 'random_skin_id', None)
        dice_state = 'enabled' if random_mode_active else 'disabled'
        
        payload = {
            "type": "random-mode-state",
            "active": random_mode_active,
            "randomSkinId": random_skin_id,
            "diceState": dice_state,
            "timestamp": int(time.time() * 1000),
        }
        
        log.debug(
            "[SkinMonitor] Broadcasting random mode state → active=%s diceState=%s randomSkinId=%s",
            random_mode_active,
            dice_state,
            random_skin_id,
        )
        
        self._send_message(json.dumps(payload))

    def broadcast_skip_base_skin(self) -> None:
        if not self.websocket_server.loop or not self.websocket_server.connections:
            return

        payload = {
            "type": "skip-base-skin",
        }

        log.debug(
            "[SkinMonitor] Broadcasting skip base skin",
        )

        self._send_message(json.dumps(payload))
    
    def broadcast_language_changed(self) -> None:
        self._send_message(json.dumps({"type": "language-changed"}))

    def broadcast_raw(self, message: str) -> None:
        self._send_message(message)

    def _send_message(self, message: str) -> None:
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        if running_loop is self.websocket_server.loop:
            self.websocket_server.loop.create_task(self.websocket_server.broadcast(message))
        else:
            asyncio.run_coroutine_threadsafe(
                self.websocket_server.broadcast(message), self.websocket_server.loop
            )
    
    def _skin_has_chromas(self, skin_id: Optional[int]) -> bool:
        if skin_id is None:
            return False
        
        if skin_id == 99007:
            return True
        
        if 99991 <= skin_id <= 99999:
            return True
        
        if skin_id in SPECIAL_BASE_SKIN_IDS:
            return True
        
        if skin_id in SPECIAL_CHROMA_SKIN_IDS:
            return True
        
        if self.skin_scraper and self.skin_scraper.cache:
            chroma_id_map = getattr(
                self.skin_scraper.cache, "chroma_id_map", None
            )
            if chroma_id_map and skin_id in chroma_id_map:
                return True
            
            try:
                chromas = self.skin_scraper.get_chromas_for_skin(skin_id)
                if chromas:
                    return True
            except Exception as e:
                log.debug(f"[SkinMonitor] Could not load chromas for skin {skin_id}: {e}")
                return False
        
        return False
