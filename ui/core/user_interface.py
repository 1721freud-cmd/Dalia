import threading

from ui.chroma.ui import ChromaUI
from utils.core.logging import get_logger

from ui.handlers.historic_mode_handler import HistoricModeHandler
from ui.handlers.randomization_handler import RandomizationHandler
from ui.handlers.skin_display_handler import SkinDisplayHandler
from ui.core.lifecycle_manager import UILifecycleManager

log = get_logger()


class UserInterface:
    def __init__(self, state, skin_scraper):
        self.state = state
        self.skin_scraper = skin_scraper
        self.lock = threading.Lock()
        
        self.current_skin_id = None
        self.current_skin_name = None
        self.current_champion_name = None
        self.current_champion_id = None
        
        self.lifecycle_manager = UILifecycleManager(state, skin_scraper)
        self.historic_handler = HistoricModeHandler(state)
        self.randomization_handler = RandomizationHandler(state, skin_scraper)
        self.skin_display_handler = None
    
    def create_click_catchers(self):
        pass
    
    def _try_show_click_blocker(self):
        pass
    
    def _show_click_blocker_on_main_thread(self):
        pass
    
    def _hide_click_blocker_with_delay(self):
        pass
    
    def create_click_catchers_for_finalization(self):
        pass
    
    def show_skin(self, skin_id: int, skin_name: str, champion_name: str = None, champion_id: int = None):
        if not self.is_ui_initialized():
            log.debug("[UI] Cannot show skin - UI not initialized")
            return
        
        with self.lock:
            if (self.current_skin_id is not None and
                self.current_skin_id == skin_id and 
                self.current_skin_name == skin_name and 
                self.current_champion_name == champion_name):
                log.debug(f"[UI] Skipping duplicate skin: {skin_name} (ID: {skin_id})")
                return
            
            old_skin_id = self.current_skin_id
            old_skin_name = self.current_skin_name
            old_champion_name = self.current_champion_name
            
            self.current_skin_id = skin_id
            self.current_skin_name = skin_name
            self.current_champion_name = champion_name
            self.current_champion_id = champion_id
            
            if not self.skin_display_handler and self.lifecycle_manager.chroma_ui:
                from ui.handlers.skin_display_handler import SkinDisplayHandler
                self.skin_display_handler = SkinDisplayHandler(
                    self.state, self.skin_scraper, self.lifecycle_manager.chroma_ui
                )
            
            if self.skin_display_handler:
                if self.skin_display_handler.chroma_ui != self.lifecycle_manager.chroma_ui:
                    self.skin_display_handler.chroma_ui = self.lifecycle_manager.chroma_ui
                
                new_base_skin_id, prev_base_skin_id = self.skin_display_handler.show_skin(
                    skin_id, skin_name, champion_name, champion_id,
                    old_skin_id, old_skin_name, old_champion_name
                )
            else:
                new_base_skin_id = None
                prev_base_skin_id = None
            
            if self.state.random_mode_active and not self.randomization_handler.randomization_in_progress:
                self.randomization_handler.cancel()
            
            self.randomization_handler.reset_on_skin_change()
            
            self.randomization_handler.update_dice_button(self.current_skin_id)
            
            self.historic_handler.check_and_activate(skin_id)
            
            if new_base_skin_id is None and self.skin_scraper and self.skin_scraper.cache:
                from utils.core.utilities import is_base_skin, get_base_skin_id_for_chroma
                chroma_id_map = self.skin_scraper.cache.chroma_id_map
                if is_base_skin(skin_id, chroma_id_map):
                    new_base_skin_id = skin_id
                else:
                    new_base_skin_id = get_base_skin_id_for_chroma(skin_id, chroma_id_map)
            
            if new_base_skin_id is not None:
                self.historic_handler.check_and_deactivate(skin_id, new_base_skin_id)
    
    def hide_all(self):
        with self.lock:
            if not self.is_ui_initialized():
                log.debug("[UI] Cannot hide - UI not initialized")
                return
            log.info("[UI] Hiding all UI components")
            if self.skin_display_handler:
                self.skin_display_handler._hide_chroma_ui()
    
    def _schedule_hide_all_on_main_thread(self):
        try:
            timer = threading.Timer(0.0, self.hide_all)
            timer.daemon = True
            timer.start()
            log.debug("[UI] hide_all() scheduled on main thread")
        except Exception as e:
            log.warning(f"[UI] Failed to schedule hide_all on main thread: {e}")
    
    def check_resolution_and_update(self):
        try:
            if self.lifecycle_manager.chroma_ui:
                pass
        except Exception as e:
            log.error(f"[UI] Error checking resolution changes: {e}")
            import traceback
            log.error(traceback.format_exc())
    
    def is_ui_initialized(self):
        return self.lifecycle_manager.is_ui_initialized()
    
    def request_ui_initialization(self):
        self.lifecycle_manager.request_ui_initialization()
    
    def process_pending_operations(self):
        if self.skin_scraper is not None and self.lifecycle_manager.skin_scraper != self.skin_scraper:
            self.lifecycle_manager.skin_scraper = self.skin_scraper
        
        initialized = self.lifecycle_manager.process_pending_operations()
        if initialized and self.lifecycle_manager.chroma_ui and not self.skin_display_handler:
            from ui.handlers.skin_display_handler import SkinDisplayHandler
            self.skin_display_handler = SkinDisplayHandler(
                self.state, self.skin_scraper, self.lifecycle_manager.chroma_ui
            )
            if self.skin_display_handler:
                self.skin_display_handler.chroma_ui = self.lifecycle_manager.chroma_ui
    
    def request_ui_destruction(self):
        self.lifecycle_manager.request_ui_destruction()
    
    def has_pending_operations(self):
        return self.lifecycle_manager.has_pending_operations()
    
    def destroy_ui(self):
        self.lifecycle_manager.destroy_ui()
        self.skin_display_handler = None
    
    def _handle_dice_click_disabled(self):
        if self.randomization_handler.handle_dice_click_disabled(self.current_skin_id):
            return
        
        lcu = self.skin_scraper.lcu if self.skin_scraper and hasattr(self.skin_scraper, 'lcu') else None
        if lcu:
            self.randomization_handler.force_base_skin_and_randomize(lcu)
    
    def _handle_dice_click_enabled(self):
        self.randomization_handler.handle_dice_click_enabled()
    
    def reset_skin_state(self):
        with self.lock:
            self.current_skin_id = None
            self.current_skin_name = None
            self.current_champion_name = None
            self.current_champion_id = None
            
            self.last_skin_name = None
            self.last_skin_id = None
            
            self.randomization_handler.randomization_started = False
            
            self.lifecycle_manager.reset_skin_state()
            
            log.debug("[UI] Skin state reset for new ChampSelect")
    
    def _show_unowned_frame(self, skin_id: int, skin_name: str, champion_name: str = None, is_same_base_chroma: bool = False):
        pass
    
    def _hide_unowned_frame(self):
        pass
    
    def _on_click_catcher_hide_clicked(self):
        pass
    
    def _on_click_catcher_clicked(self, instance_name: str):
        pass
    
    def _create_show_instances_for_panel(self, panel_name: str):
        pass
    
    def _destroy_all_show_instances(self):
        pass
    
    def _hide_all_ui_elements(self):
        pass
    
    def _show_all_ui_elements(self):
        pass
    
    def show_click_catcher_hide(self, x, y, width=50, height=50):
        pass
    
    def hide_click_catcher_hide(self):
        pass
    
    def show_click_catcher(self, instance_name: str):
        pass
    
    def hide_click_catcher(self, instance_name: str):
        pass
    
    def show_all_click_catchers(self):
        pass
    
    def hide_all_click_catchers(self):
        pass
    
    def _show_click_catchers(self):
        pass
    
    def cleanup(self):
        with self.lock:
            if self.lifecycle_manager.chroma_ui:
                self.lifecycle_manager.chroma_ui.cleanup()
            log.info("[UI] All UI components cleaned up")
    
    @property
    def chroma_ui(self):
        return self.lifecycle_manager.chroma_ui
    
    @property
    def _force_reinitialize(self) -> bool:
        return self.lifecycle_manager.force_reinitialize
    
    @_force_reinitialize.setter
    def _force_reinitialize(self, value: bool):
        self.lifecycle_manager.force_reinitialize = value
    
    @property
    def _pending_ui_initialization(self) -> bool:
        return self.lifecycle_manager._pending_ui_initialization
    
    @_pending_ui_initialization.setter
    def _pending_ui_initialization(self, value: bool):
        self.lifecycle_manager._pending_ui_initialization = value


_user_interface = None


def get_user_interface(state=None, skin_scraper=None) -> UserInterface:
    global _user_interface
    if _user_interface is None:
        if state is None:
            raise ValueError("state parameter is required when creating a new UserInterface instance")
        _user_interface = UserInterface(state, skin_scraper)
    else:
        if state is not None:
            if _user_interface.state is None or _user_interface.state != state:
                _user_interface.state = state
                if _user_interface.historic_handler:
                    _user_interface.historic_handler.state = state
                if _user_interface.randomization_handler:
                    _user_interface.randomization_handler.state = state
                if _user_interface.skin_display_handler:
                    _user_interface.skin_display_handler.state = state
                if _user_interface.lifecycle_manager:
                    _user_interface.lifecycle_manager.state = state
        if skin_scraper is not None:
            if _user_interface.skin_scraper is None or _user_interface.skin_scraper != skin_scraper:
                _user_interface.skin_scraper = skin_scraper
                if _user_interface.randomization_handler:
                    _user_interface.randomization_handler.skin_scraper = skin_scraper
                if _user_interface.lifecycle_manager:
                    _user_interface.lifecycle_manager.skin_scraper = skin_scraper
    return _user_interface
