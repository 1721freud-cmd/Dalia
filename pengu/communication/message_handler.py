#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Message Handler
Routes and handles different WebSocket message types
"""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from config import get_config_option, set_config_option
from injection.mods.storage import ModStorageService
from utils.core.paths import get_asset_path
from ui.handlers.randomization_handler import cancel_random_mode_for_selection

log = logging.getLogger(__name__)

def _is_unc_path(path_value: str) -> bool:
    """Return True for UNC/device paths that can trigger network auth/probing."""
    stripped = path_value.strip()
    return stripped.startswith(("\\\\", "//"))


class MessageHandler:
    """Handles routing and processing of WebSocket messages"""
    
    def __init__(
        self,
        shared_state,
        websocket_server,
        broadcaster,
        skin_processor,
        flow_controller,
        skin_scraper=None,
        mod_storage: Optional[ModStorageService] = None,
        injection_manager=None,
        port: int = 50000,
    ):
        """Initialize message handler
        
        Args:
            shared_state: Shared application state
            websocket_server: WebSocket server instance
            broadcaster: Broadcaster instance
            skin_processor: Skin processor instance
            flow_controller: Flow controller instance
            skin_scraper: LCU skin scraper instance
            mod_storage: Mod storage service instance
            injection_manager: Injection manager instance
            port: Server port
        """
        self.shared_state = shared_state
        self.websocket_server = websocket_server
        self.broadcaster = broadcaster
        self.skin_processor = skin_processor
        self.flow_controller = flow_controller
        self.skin_scraper = skin_scraper
        self.port = port
        self.mod_storage = mod_storage or ModStorageService()
        self.injection_manager = injection_manager

    def _is_valid_local_league_path(self, game_path: str) -> bool:
        """Validate a League install path without touching UNC/network paths."""
        if not isinstance(game_path, str):
            return False

        cleaned = game_path.strip()
        if not cleaned or _is_unc_path(cleaned):
            return False

        game_dir = Path(cleaned)
        if not game_dir.is_absolute():
            return False

        try:
            if game_dir.exists() and game_dir.is_dir():
                from config import GAME_EXECUTABLE_NAMES
                return any((game_dir / name).is_file() for name in GAME_EXECUTABLE_NAMES)
        except Exception as e:
            log.debug(f"[Settings] Could not validate League path {game_path!r}: {e}")
            return False

        return False
    
    def handle_message(self, message: str) -> None:
        """Handle incoming WebSocket message
        
        Args:
            message: JSON message string
        """
        try:
            payload = json.loads(message)
        except json.JSONDecodeError as exc:
            log.warning("[SkinMonitor] Invalid payload: %s (%s)", message, exc)
            return
        
        if not isinstance(payload, dict):
            log.warning("[SkinMonitor] Ignoring payload that is not an object: %.200s", message)
            return

        payload_type = payload.get("type")
        # An error escaping here would end the bridge connection and drop
        # every message after it. A handler that keeps failing (on every
        # hover, say) is reported once per message type and error.
        try:
            self._route(payload_type, payload)
        except Exception as e:  # noqa: BLE001
            key = (payload_type, repr(e))
            if key != getattr(self, "_last_route_error", None):
                self._last_route_error = key
                log.exception("[SkinMonitor] Failed to handle %s: %s", payload_type, e)

    def _route(self, payload_type: Optional[str], payload: dict) -> None:
        # Route to appropriate handler
        if payload_type in {"chroma-log", "plugin-log"}:
            self._handle_chroma_log(payload)
        elif payload_type == "request-local-preview":
            self._handle_request_local_preview(payload)
        elif payload_type == "request-local-asset":
            self._handle_request_local_asset(payload)
        elif payload_type == "chroma-selection":
            self._handle_chroma_selection(payload)
        elif payload_type == "dice-button-click":
            self._handle_dice_button_click(payload)
        elif payload_type == "settings-request":
            self._handle_settings_request(payload)
        elif payload_type == "game-path-save":
            self._handle_game_path_save(payload)
        elif payload_type == "appear-offline":
            self._handle_appear_offline(payload)
        elif payload_type == "auto-accept":
            self._handle_auto_accept(payload)
        elif payload_type == "find-match-hover":
            self._handle_find_match_hover(payload)
        elif payload_type == "dismiss-historic":
            self._handle_dismiss_historic(payload)
        elif payload.get("skin"):
            # Handle skin detection message
            self._handle_skin_detection(payload)
    
    def _handle_chroma_log(self, payload: dict) -> None:
        """Forward structured plugin logs at their requested severity."""
        source = str(payload.get("source") or "UnknownPlugin")[:64]
        event = payload.get("event") or payload.get("message") or "unknown"
        level = str(payload.get("level") or "info").lower()
        logger = {
            "debug": log.debug,
            "warn": log.warning,
            "warning": log.warning,
            "error": log.error,
            "critical": log.critical,
        }.get(level, log.info)
        details = payload.get("data")
        if details is None:
            logger("[PLUGIN:%s] %s", source, event)
        else:
            logger("[PLUGIN:%s] %s | %s", source, event, details)
    
    def _handle_request_local_preview(self, payload: dict) -> None:
        """Handle request for local preview image"""
        champion_id = payload.get("championId")
        skin_id = payload.get("skinId")
        chroma_id = payload.get("chromaId")
        
        if champion_id and skin_id and chroma_id:
            try:
                from ui.chroma.preview_manager import get_preview_manager
                preview_manager = get_preview_manager()
                
                preview_path = preview_manager.get_preview_path(
                    champion_name="",
                    skin_name="",
                    chroma_id=chroma_id if chroma_id != skin_id else None,
                    skin_id=skin_id,
                    champion_id=champion_id
                )
                
                if preview_path and preview_path.exists():
                    http_url = f"http://localhost:{self.port}/preview/{champion_id}/{skin_id}/{chroma_id}/{chroma_id}.png"
                    log.debug(f"[SkinMonitor] Local preview found: {preview_path} -> {http_url}")
                    
                    response_payload = {
                        "type": "local-preview-url",
                        "championId": champion_id,
                        "skinId": skin_id,
                        "chromaId": chroma_id,
                        "url": http_url,
                        "timestamp": int(time.time() * 1000),
                    }
                    self._send_response(json.dumps(response_payload))
                else:
                    log.debug(f"[SkinMonitor] Local preview not found: champion={champion_id}, skin={skin_id}, chroma={chroma_id}")
            except Exception as e:
                log.debug(f"[SkinMonitor] Failed to get local preview: {e}")
    
    def _handle_request_local_asset(self, payload: dict) -> None:
        """Handle request for local asset"""
        asset_path = payload.get("assetPath")
        chroma_id = payload.get("chromaId")
        
        if asset_path:
            try:
                asset_file = get_asset_path(asset_path)
                
                if asset_file and asset_file.exists():
                    encoded_asset_path = quote(asset_path.replace(chr(92), "/"), safe="/")
                    http_url = f"http://localhost:{self.port}/asset/{encoded_asset_path}"
                    log.debug(f"[SkinMonitor] Local asset found: {asset_file} -> {http_url}")
                    
                    response_payload = {
                        "type": "local-asset-url",
                        "assetPath": asset_path,
                        "chromaId": chroma_id,
                        "url": http_url,
                        "timestamp": int(time.time() * 1000),
                    }
                    self._send_response(json.dumps(response_payload))
                else:
                    log.debug(f"[SkinMonitor] Local asset not found: {asset_path}")
            except Exception as e:
                log.debug(f"[SkinMonitor] Failed to get local asset: {e}")
    
    def _handle_chroma_selection(self, payload: dict) -> None:
        """Handle chroma selection from JavaScript"""
        chroma_id = payload.get("chromaId") or payload.get("skinId")
        chroma_name = payload.get("chromaName") or "Unknown"
        
        if chroma_id is not None:
            from ui.chroma.selector import get_chroma_selector
            chroma_selector = get_chroma_selector()
            
            if chroma_selector:
                chroma_selector._on_chroma_selected(chroma_id, chroma_name)
                log.info(f"[SkinMonitor] Chroma selected via ChromaSelector: {chroma_name} (ID: {chroma_id})")
                
                if chroma_selector.panel:
                    try:
                        chroma_selector.panel._on_chroma_selected_wrapper(chroma_id, chroma_name)
                    except Exception as e:
                        log.debug(f"[SkinMonitor] Failed to call panel wrapper: {e}")
                        self.broadcaster.broadcast_chroma_state()
                else:
                    self.broadcaster.broadcast_chroma_state()
            else:
                # Fallback
                self.shared_state.selected_chroma_id = chroma_id if chroma_id != 0 else None
                self.shared_state.last_hovered_skin_id = chroma_id
                log.info(f"[SkinMonitor] Chroma selected (fallback): {chroma_name} (ID: {chroma_id})")
                cancel_random_mode_for_selection(
                    self.shared_state, chroma_id, f"chroma selection (chromaId={chroma_id})"
                )
                
                try:
                    from ui.chroma.panel import get_chroma_panel
                    panel = get_chroma_panel(state=self.shared_state)
                    if panel:
                        panel._on_chroma_selected_wrapper(chroma_id, chroma_name)
                    else:
                        self.broadcaster.broadcast_chroma_state()
                except Exception as e:
                    log.debug(f"[SkinMonitor] Failed to call panel wrapper in fallback: {e}")
                    self.broadcaster.broadcast_chroma_state()
    
    def _handle_find_match_hover(self, payload: dict) -> None:
        """Handle Find-Match button hover — force base skins immediately."""
        t0 = time.perf_counter()
        js_ts = payload.get("timestamp", 0)
        now_ms = int(time.time() * 1000)
        latency = now_ms - js_ts if js_ts else "?"
        log.info(f"[SkinMonitor] Find-Match hover received (JS→Py latency: {latency}ms)")
        self.shared_state._find_match_hover_at = t0
        callback = getattr(self.shared_state, "force_base_skins_callback", None)
        if callback:
            try:
                callback()
                elapsed_ms = (time.perf_counter() - t0) * 1000
                log.info(f"[SkinMonitor] Base skin force completed in {elapsed_ms:.0f}ms")
            except Exception as e:
                log.warning(f"[SkinMonitor] Base skin force failed: {e}")
        else:
            log.debug("[SkinMonitor] No force_base_skins_callback registered")

    def _handle_dice_button_click(self, payload: dict) -> None:
        """Handle dice button click"""
        button_state = payload.get("state", "disabled")
        log.info(f"[SkinMonitor] Dice button clicked from JavaScript: state={button_state}")
        
        try:
            from ui.core.user_interface import get_user_interface
            ui = get_user_interface(self.shared_state, self.skin_scraper)
            
            if button_state == "disabled":
                ui._handle_dice_click_disabled()
            elif button_state == "enabled":
                ui._handle_dice_click_enabled()
            else:
                log.warning(f"[SkinMonitor] Unknown dice button state: {button_state}")
        except Exception as e:
            log.error(f"[SkinMonitor] Failed to handle dice button click: {e}")
    
    def _handle_settings_request(self, payload: dict) -> None:
        """Handle settings request"""
        from config import APP_VERSION
        game_path = get_config_option("General", "leaguePath") or ""
        path_valid = self._is_valid_local_league_path(game_path)
        if not path_valid:
            # The game moved or was never found: the client is open, so it tells where it is
            from injection.config.config_manager import ConfigManager
            from injection.game.game_detector import GameDetector
            found = GameDetector(ConfigManager()).detect_game_dir()
            if found:
                game_path, path_valid = str(found), True

        self._send_response(json.dumps({
            "type": "settings-data",
            "gamePath": game_path,
            "gamePathValid": path_valid,
            "version": APP_VERSION,
            "appearOffline": self._appears_offline(),
            "autoAccept": self._auto_accepts(),
        }))
        log.info(f"[SkinMonitor] Settings data sent: gamePath={game_path}, valid={path_valid}")

    def _handle_appear_offline(self, payload: dict) -> None:
        """Show the player offline to their friends, or online again."""
        offline = getattr(self.shared_state, "appear_offline", None)
        if offline:
            offline.set_enabled(bool(payload.get("enabled")))
        self._send_response(json.dumps({"type": "appear-offline", "enabled": self._appears_offline()}))

    def _handle_auto_accept(self, payload: dict) -> None:
        """Accept found matches for the player, or leave them to them."""
        auto_accept = getattr(self.shared_state, "auto_accept", None)
        if auto_accept:
            auto_accept.set_enabled(bool(payload.get("enabled")))
        self._send_response(json.dumps({"type": "auto-accept", "enabled": self._auto_accepts()}))

    def _auto_accepts(self) -> bool:
        return bool(getattr(getattr(getattr(self, "shared_state", None), "auto_accept", None), "enabled", False))

    def _appears_offline(self) -> bool:
        return bool(getattr(getattr(getattr(self, "shared_state", None), "appear_offline", None), "enabled", False))

    def _handle_game_path_save(self, payload: dict) -> None:
        """Save the game folder the player typed, once it holds the game"""
        game_path = str(payload.get("gamePath") or "").strip()
        valid = self._is_valid_local_league_path(game_path)
        if valid:
            from injection.config.config_manager import ConfigManager
            set_config_option("General", "leaguePath", game_path)
            client_path = ConfigManager().infer_client_path_from_league_path(game_path)
            if client_path:
                set_config_option("General", "clientPath", client_path)
            log.info(f"[SkinMonitor] League path updated to: {game_path}, client path: {client_path}")
        self._send_response(json.dumps({"type": "game-path-result", "gamePath": game_path, "valid": valid}))

    def _handle_dismiss_historic(self, payload: dict) -> None:
        """Dismiss historic mode (close-button on popup)"""
        try:
            from utils.core.historic import (
                clear_historic_entry,
                get_historic_skin_for_champion,
                is_custom_mod_path,
            )

            champ_id = (
                self.shared_state.locked_champ_id
                or self.shared_state.hovered_champ_id
            )
            historic_value = (
                get_historic_skin_for_champion(int(champ_id))
                if champ_id is not None
                else None
            )
            if champ_id is not None and is_custom_mod_path(historic_value):
                clear_historic_entry(int(champ_id))
                log.info("[Dismiss] Cleared custom historic entry for champion %s", champ_id)
        except Exception as exc:
            log.debug("[Dismiss] Failed to clear custom historic entry: %s", exc)

        self.shared_state.historic_mode_active = False
        self.shared_state.historic_skin_id = None
        self.shared_state.historic_first_detection_done = True
        log.info("[Dismiss] Historic mode dismissed via popup close button")

        # Broadcast cleared state
        try:
            if hasattr(self.shared_state, "ui_skin_thread") and self.shared_state.ui_skin_thread:
                self.shared_state.ui_skin_thread._broadcast_historic_state()
        except Exception as exc:
            log.debug("[Dismiss] Failed to broadcast historic state: %s", exc)

    def _handle_skin_detection(self, payload: dict) -> None:
        """Handle skin detection message"""
        skin_name = payload.get("skin")
        if not isinstance(skin_name, str) or not skin_name.strip():
            return

        # Always remember last hover text, even if we currently gate payload processing
        # (e.g. before lock / during phase transitions). This prevents reconnects from
        # causing "no last hovered skin" at injection time.
        try:
            self.shared_state.ui_last_text = skin_name.strip()
        except Exception as e:
            log.debug('[SkinMonitor] Could not store last hovered skin text: %s', e)
        
        if not self.flow_controller.should_process_payload():
            return
        
        skin_name = skin_name.strip()
        if skin_name == self.skin_processor.last_skin_name:
            return
        
        self.skin_processor.last_skin_name = skin_name
        self.skin_processor.process_skin_name(skin_name, self.broadcaster)
    
    def _send_response(self, message: str) -> None:
        """Send response message to clients"""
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
