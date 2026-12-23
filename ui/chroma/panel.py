import threading
from typing import Callable, List, Dict
from utils.core.logging import get_logger, log_event, log_action, log_success
from utils.core.utilities import is_default_skin, is_owned, is_base_skin_owned

log = get_logger()


class ChromaPanelManager:
    def __init__(self, on_chroma_selected: Callable[[int, str], None] = None, state=None, lcu=None):
        self.on_chroma_selected = on_chroma_selected
        self.state = state
        self.lcu = lcu
        self.is_initialized = False
        self.pending_show = None
        self.pending_hide = False
        self.pending_create = False
        self.pending_destroy = False
        self.pending_rebuild = False
        self.current_skin_id = None
        self.current_skin_name = None
        self.current_chromas = None
        self.current_champion_name = None
        self.current_champion_id = None
        self.current_selected_chroma_id = None
        self.current_chroma_color = None
        self.current_chroma_colors = None
        self.lock = threading.RLock()
        self._rebuilding = False
    
    def request_create(self):
        with self.lock:
            if not self.is_initialized:
                self.pending_create = True
                log.debug("[CHROMA] Create panel requested")
    
    def request_destroy(self):
        with self.lock:
            self.pending_destroy = True
            log.debug("[CHROMA] Destroy panel requested")
    
    def request_rebuild(self):
        with self.lock:
            if not self._rebuilding:
                self.pending_rebuild = True
                log.info("[CHROMA] Rebuild requested (widgets will be destroyed and recreated)")
            else:
                log.debug("[CHROMA] Rebuild already in progress, ignoring duplicate request")
    
    def update_positions(self):
        return
    
    def _create_widgets(self):
        if not self.is_initialized:
            self.is_initialized = True
            log.debug("[CHROMA] _create_widgets called in headless mode (no Qt widgets created)")
    
    def _on_click_catcher_clicked(self):
        pass
    
    def _destroy_widgets(self):
        self.is_initialized = False
        self.last_skin_name = None
        self.last_chromas = None
    
    def _on_chroma_selected_wrapper(self, chroma_id: int, chroma_name: str):
        if self.on_chroma_selected:
            self.on_chroma_selected(chroma_id, chroma_name)
        
        with self.lock:
            self.current_selected_chroma_id = chroma_id if chroma_id != 0 else None
            
            chroma_colors = None
            chroma_color = None
            chroma_data = None
            
            if chroma_id != 0 and self.current_chromas:
                for chroma in self.current_chromas:
                    if chroma.get('id') == chroma_id:
                        chroma_data = chroma
                        break
            
            if not chroma_data and chroma_id != 0:
                try:
                    from ui.chroma.selector import get_chroma_selector
                    chroma_selector = get_chroma_selector()
                    if chroma_selector and chroma_selector.skin_scraper and chroma_selector.skin_scraper.cache:
                        chroma_data = chroma_selector.skin_scraper.cache.chroma_id_map.get(chroma_id)
                        if chroma_data:
                            log.debug(f"[CHROMA] Found chroma data in skin scraper cache for chroma {chroma_id}")
                except Exception as e:
                    log.debug(f"[CHROMA] Failed to get chroma data from skin scraper: {e}")
            
            if chroma_data:
                colors = chroma_data.get('colors', [])
                if colors:
                    if len(colors) >= 2:
                        first_color = colors[0] if not colors[0].startswith('#') else colors[0][1:]
                        second_color = colors[1] if not colors[1].startswith('#') else colors[1][1:]
                        
                        if first_color == second_color:
                            selected_color = colors[0]
                            chroma_color = selected_color if not selected_color.startswith('#') else selected_color[1:]
                            if not chroma_color.startswith('#'):
                                chroma_color = f"#{chroma_color}"
                        else:
                            chroma_colors = [colors[0], colors[1]]
                            chroma_colors = [color if color.startswith('#') else f"#{color}" for color in chroma_colors]
                    elif len(colors) == 1:
                        selected_color = colors[0]
                        chroma_color = selected_color if not selected_color.startswith('#') else selected_color[1:]
                        if not chroma_color.startswith('#'):
                            chroma_color = f"#{chroma_color}"
            
            self.current_chroma_color = chroma_color
            self.current_chroma_colors = chroma_colors
            log.debug(f"[CHROMA] Chroma colors tracked: {chroma_colors if chroma_colors else chroma_color if chroma_color else 'rainbow'}")
            
            log_event(log, f"Chroma selected: {chroma_name}" if chroma_id != 0 else "Base skin selected", "✨")
            
            try:
                if self.state and hasattr(self.state, 'ui_skin_thread') and self.state.ui_skin_thread:
                    self.state.ui_skin_thread._broadcast_chroma_state()
            except Exception as e:
                log.debug(f"[CHROMA] Failed to broadcast chroma state: {e}")
    
    def show_button_for_skin(self, skin_id: int, skin_name: str, chromas: List[Dict], champion_name: str = None, is_chroma_selection: bool = False, champion_id: int = None):
        with self.lock:
            if self.pending_hide:
                self.pending_hide = False
                log.debug("[CHROMA] Clearing pending_hide flag - showing button for skin")
            
            is_different_skin = (self.current_skin_id is not None and 
                               self.current_skin_id != skin_id)
            
            if is_different_skin and not is_chroma_selection:
                log.debug(f"[CHROMA] Switching skins - hiding wheel and resetting selection")
                self.pending_hide = True
                self.current_selected_chroma_id = None
                self.current_chroma_color = None
                self.current_chroma_colors = None
            elif is_chroma_selection:
                log.debug(f"[CHROMA] Chroma selection for same base skin - preserving selection")
            
            self.current_skin_id = skin_id
            self.current_skin_name = skin_name
            self.current_chromas = chromas
            self.current_champion_name = champion_name
            self.current_champion_id = champion_id
            
            self.current_base_skin_id = skin_id
            if chromas and len(chromas) > 0:
                first_chroma = chromas[0]
                if 'skinId' in first_chroma:
                    self.current_base_skin_id = first_chroma['skinId']
                    log.debug(f"[CHROMA] Using base skin ID {self.current_base_skin_id} for previews (original skin_id: {skin_id})")
                else:
                    log.warning(f"[CHROMA] First chroma missing skinId field: {first_chroma}")
            else:
                log.debug(f"[CHROMA] No chromas found, using original skin_id {skin_id} as base skin ID")
            
            if not self.is_initialized:
                self.request_create()
                log.debug(f"[CHROMA] Widgets not initialized yet - will be created for {skin_name}")
            
            try:
                if self.state and hasattr(self.state, 'ui_skin_thread') and self.state.ui_skin_thread:
                    self.state.ui_skin_thread._broadcast_chroma_state()
            except Exception as e:
                log.debug(f"[CHROMA] Failed to broadcast chroma state on show: {e}")
            
    
    def show_wheel_directly(self):
        with self.lock:
            if self.current_skin_name and self.current_chromas:
                log.info(f"[CHROMA] Request to show panel for {self.current_skin_name}")
                self.pending_show = (self.current_skin_name, self.current_chromas)
    
    def process_pending(self):
        if not self.lock.acquire(blocking=False):
            return
        
        try:
            if self.pending_create:
                self.pending_create = False
                self._create_widgets()
            
            if self.pending_rebuild:
                self.pending_rebuild = False
            
            if self.pending_destroy:
                self.pending_destroy = False
                try:
                    self._destroy_widgets()
                except Exception as e:
                    log.error(f"[CHROMA] Error destroying widgets: {e}")
                return
            
            if self.pending_show:
                skin_name, chromas = self.pending_show
                self.pending_show = None

                if self.state:
                    self.state.chroma_panel_open = True
                    self.state.chroma_panel_skin_name = skin_name
                    log.debug(f"[CHROMA] (headless) UI detection paused - virtual panel open (skin: {skin_name})")
            
            if self.pending_hide:
                self.pending_hide = False
                
                if self.state:
                    self.state.chroma_panel_open = False
                    log.debug("[CHROMA] (headless) UI detection resumed - virtual panel closed")
        finally:
            self.lock.release()
    
    def hide(self):
        with self.lock:
            self.pending_hide = True
    
    def cleanup(self):
        try:
            import time
            lock_acquired = False
            try:
                lock_acquired = self.lock.acquire(timeout=0.05)
                if not lock_acquired:
                    log.debug("[CHROMA] Could not acquire lock for cleanup - forcing destruction")
            except Exception as e:
                log.debug(f"[CHROMA] Lock acquisition failed: {e} - forcing destruction")
            
            try:
                if self.is_initialized:
                    self._destroy_widgets()
                else:
                    log.debug("[CHROMA] Not initialized, requesting destruction")
                    self.request_destroy()
            finally:
                if lock_acquired:
                    self.lock.release()
                    
        except Exception as e:
            log.error(f"[CHROMA] Error during cleanup: {e}")
            import traceback
            log.error(f"[CHROMA] Cleanup traceback: {traceback.format_exc()}")
    
    
_chroma_panel_manager = None


def clear_global_panel_manager():
    global _chroma_panel_manager
    _chroma_panel_manager = None


def get_chroma_panel(state=None, lcu=None) -> ChromaPanelManager:
    global _chroma_panel_manager
    if _chroma_panel_manager is None:
        _chroma_panel_manager = ChromaPanelManager(state=state, lcu=lcu)
    return _chroma_panel_manager
