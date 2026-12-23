import threading
from typing import TYPE_CHECKING, Optional

from ui.chroma.panel import get_chroma_panel
from ui.chroma.special_cases import ChromaSpecialCases
from ui.chroma.selection_handler import ChromaSelectionHandler
from utils.core.logging import get_logger
from utils.core.utilities import is_owned
from utils.core.validation import validate_skin_id, validate_skin_name

log = get_logger()


class ChromaSelector:
    def __init__(self, skin_scraper, state):
        self.skin_scraper = skin_scraper
        self.state = state
        self.lock = threading.Lock()
        self.current_skin_id = None
        
        lcu = skin_scraper.lcu if skin_scraper and hasattr(skin_scraper, 'lcu') else None
        self.panel = get_chroma_panel(state=state, lcu=lcu)
        
        self.selection_handler = ChromaSelectionHandler(state, skin_scraper, self.panel, self.current_skin_id)
        
        self.panel.on_chroma_selected = self._on_chroma_selected
    
    def _on_chroma_selected(self, chroma_id, chroma_name: str):
        self.selection_handler.current_skin_id = self.current_skin_id
        self.selection_handler.handle_selection(chroma_id, chroma_name)
    
    def should_show_chroma_panel(self, skin_id: int) -> bool:
        validate_skin_id(skin_id)
        
        try:
            chromas = self.skin_scraper.get_chromas_for_skin(skin_id)
            return bool(chromas)
        except Exception as e:
            log.debug(f"[CHROMA] Error checking chromas for skin {skin_id}: {e}")
            return False
    
    def show_button_for_skin(self, skin_id: int, skin_name: str, champion_name: str = None, champion_id: int = None):
        validate_skin_id(skin_id)
        validate_skin_name(skin_name)
        
        with self.lock:
            base_skin_id = skin_id
            
            if ChromaSpecialCases.is_elementalist_form(skin_id):
                base_skin_id = 99007
                log.debug(f"[CHROMA] Detected Elementalist Lux form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_mordekaiser_form(skin_id):
                base_skin_id = 82054
                log.debug(f"[CHROMA] Detected Sahn Uzal Mordekaiser form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_morgana_form(skin_id):
                base_skin_id = 25080
                log.debug(f"[CHROMA] Detected Spirit Blossom Morgana form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_sett_form(skin_id):
                base_skin_id = 875066
                log.debug(f"[CHROMA] Detected Radiant Sett form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_seraphine_form(skin_id):
                base_skin_id = 147001
                log.debug(f"[CHROMA] Detected KDA Seraphine form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_viego_form(skin_id):
                base_skin_id = 234043
                log.debug(f"[CHROMA] Detected Viego form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif ChromaSpecialCases.is_missfortune_form(skin_id):
                base_skin_id = 21016
                log.debug(f"[CHROMA] Detected Gun Goddess Miss Fortune form {skin_id}, using base skin {base_skin_id} for chroma data")
            elif self.skin_scraper and self.skin_scraper.cache:
                if skin_id in self.skin_scraper.cache.chroma_id_map:
                    chroma_data = self.skin_scraper.cache.chroma_id_map[skin_id]
                    base_skin_id = chroma_data.get('skinId')
                    log.debug(f"[CHROMA] Detected chroma {skin_id}, using base skin {base_skin_id} for chroma data")
            
            chromas = ChromaSpecialCases.get_chromas_for_special_skin(base_skin_id)
            if chromas is None:
                chromas = self.skin_scraper.get_chromas_for_skin(base_skin_id)
            
            owned_count = 0
            if chromas:
                for chroma in chromas:
                    chroma_id = chroma.get('id')
                    is_owned_var = is_owned(chroma_id, self.state.owned_skin_ids)
                    chroma['is_owned'] = is_owned_var
                    if is_owned_var:
                        owned_count += 1
            
            if chromas:
                log.debug(f"[CHROMA] Updating button for {skin_name} ({len(chromas)} total chromas, {owned_count} owned, {len(chromas) - owned_count} unowned)")
            else:
                log.debug(f"[CHROMA] Showing button for {skin_name} (no chromas)")
            
            is_chroma_selection = self._check_chroma_selection(skin_id)
            
            self.current_skin_id = skin_id
            self.selection_handler.current_skin_id = skin_id
            
            try:
                self.panel.show_button_for_skin(skin_id, skin_name, chromas or [], champion_name, is_chroma_selection, champion_id)
            except Exception as e:
                log.error(f"[CHROMA] Failed to show button: {e}")
    
    def _check_chroma_selection(self, skin_id: int) -> bool:
        if self.current_skin_id is None or self.current_skin_id == skin_id:
            return False
        
        log.debug(f"[CHROMA] Checking chroma selection: current={self.current_skin_id} -> new={skin_id}")
        
        current_base_id = self._get_base_skin_id(self.current_skin_id)
        new_base_id = self._get_base_skin_id(skin_id)
        
        is_new_chroma = new_base_id != skin_id
        is_chroma_selection = (
            current_base_id == new_base_id and is_new_chroma
        )
        log.debug(f"[CHROMA] Base skin comparison: {current_base_id} == {new_base_id} -> is_chroma_selection={is_chroma_selection}")
        
        return is_chroma_selection
    
    def _get_base_skin_id(self, skin_id: int) -> int:
        base_skin_id = ChromaSpecialCases.get_base_skin_id_for_special(skin_id)
        if base_skin_id is not None:
            return base_skin_id
        if self.skin_scraper and self.skin_scraper.cache and skin_id in self.skin_scraper.cache.chroma_id_map:
            return self.skin_scraper.cache.chroma_id_map[skin_id].get('skinId', skin_id)
        return skin_id
    
    def hide(self):
        with self.lock:
            self.panel.hide()
            self.state.pending_chroma_selection = False
            self.current_skin_id = None
            self.selection_handler.current_skin_id = None
    
    def cleanup(self):
        with self.lock:
            if self.panel:
                try:
                    self.panel.cleanup()
                except Exception as e:
                    log.debug(f"[CHROMA] Error cleaning up panel: {e}")


_chroma_selector = None


def init_chroma_selector(skin_scraper, state):
    global _chroma_selector
    _chroma_selector = ChromaSelector(skin_scraper, state)
    log.debug("[CHROMA] Chroma selector initialized")
    return _chroma_selector


def get_chroma_selector() -> Optional[ChromaSelector]:
    return _chroma_selector
