from typing import Optional
from state import SharedState
from utils.core.logging import get_logger
from utils.core.utilities import (
    is_owned, is_chroma_id, get_base_skin_id_for_chroma,
    is_base_skin_owned, is_base_skin
)

log = get_logger()


class SkinDisplayHandler:
    def __init__(self, state: SharedState, skin_scraper=None, chroma_ui=None):
        self.state = state
        self.skin_scraper = skin_scraper
        self.chroma_ui = chroma_ui
        self._last_base_skin_id: Optional[int] = None
    
    def show_skin(
        self,
        skin_id: int,
        skin_name: str,
        champion_name: str = None,
        champion_id: int = None,
        current_skin_id: Optional[int] = None,
        current_skin_name: Optional[str] = None,
        current_champion_name: Optional[str] = None,
    ) -> tuple[Optional[int], Optional[int]]:
        if (current_skin_id is not None and
            current_skin_id == skin_id and 
            current_skin_name == skin_name and 
            current_champion_name == champion_name):
            log.debug(f"[UI] Skipping duplicate skin: {skin_name} (ID: {skin_id})")
            return None, None
        
        log.info(f"[UI] Showing skin: {skin_name} (ID: {skin_id})")
        
        prev_skin_id = current_skin_id
        prev_base_skin_id = None
        if prev_skin_id is not None:
            prev_chroma_id_map = self.skin_scraper.cache.chroma_id_map if self.skin_scraper and self.skin_scraper.cache else None
            prev_base_skin_id = prev_skin_id if is_base_skin(prev_skin_id, prev_chroma_id_map) else get_base_skin_id_for_chroma(prev_skin_id, prev_chroma_id_map)
        
        is_chroma_selection = self._is_chroma_selection_for_same_base_skin(skin_id, skin_name, current_skin_id)
        
        has_chromas = self.skin_has_chromas(skin_id)
        
        is_owned_var = is_owned(skin_id, self.state.owned_skin_ids)
        chroma_id_map = self.skin_scraper.cache.chroma_id_map if self.skin_scraper and self.skin_scraper.cache else None
        is_base_skin_var = is_base_skin(skin_id, chroma_id_map)
        new_base_skin_id = skin_id if is_base_skin_var else get_base_skin_id_for_chroma(skin_id, chroma_id_map)
        
        base_skin_owned = is_base_skin_owned(skin_id, self.state.owned_skin_ids, chroma_id_map)
        
        is_elementalist_form = 99991 <= skin_id <= 99999
        is_mordekaiser_form = skin_id in (82998, 82999)
        is_morgana_form = skin_id == 25999
        is_sett_form = skin_id in (875998, 875999)
        is_seraphine_form = skin_id in (147002, 147003)
        is_viego_form = skin_id in (234994, 234995, 234996, 234997, 234998, 234999)
        
        is_same_base_chroma = (not is_base_skin_var) and (prev_base_skin_id is not None) and (new_base_skin_id == prev_base_skin_id)
        
        should_show_chroma_ui = has_chromas
        
        log.debug(f"[UI] Skin analysis: has_chromas={has_chromas}, is_owned={is_owned_var}, is_base_skin={is_base_skin_var}, base_skin_owned={base_skin_owned}, is_elementalist_form={is_elementalist_form}, is_mordekaiser_form={is_mordekaiser_form}, is_morgana_form={is_morgana_form}, is_sett_form={is_sett_form}, is_seraphine_form={is_seraphine_form}, is_viego_form={is_viego_form}, is_chroma_selection={is_chroma_selection}")
        log.debug(f"[UI] Will show: chroma_ui={should_show_chroma_ui}")
        
        if should_show_chroma_ui:
            self._show_chroma_ui(skin_id, skin_name, champion_name, champion_id)
        else:
            self._hide_chroma_ui()
        
        self._last_base_skin_id = new_base_skin_id if new_base_skin_id is not None else (skin_id if is_base_skin_var else None)
        
        return new_base_skin_id, prev_base_skin_id
    
    def skin_has_chromas(self, skin_id: int) -> bool:
        try:
            if skin_id == 99007:
                log.debug(f"[UI] Elementalist Lux detected - has Forms instead of chromas")
                return True
            
            if 99991 <= skin_id <= 99999:
                log.debug(f"[UI] Elementalist Lux form detected - considered as chroma")
                return True
            
            if skin_id == 82054:
                log.debug(f"[UI] Sahn Uzal Mordekaiser detected - has Forms instead of chromas")
                return True
            
            if skin_id in (82998, 82999):
                log.debug(f"[UI] Sahn Uzal Mordekaiser form detected - considered as chroma")
                return True
            
            if skin_id == 25080:
                log.debug(f"[UI] Spirit Blossom Morgana detected - has Forms instead of chromas")
                return True
            
            if skin_id == 25999:
                log.debug(f"[UI] Spirit Blossom Morgana form detected - considered as chroma")
                return True
            
            if skin_id == 875066:
                log.debug(f"[UI] Radiant Sett detected - has Forms instead of chromas")
                return True
            
            if skin_id in (875998, 875999):
                log.debug(f"[UI] Radiant Sett form detected - considered as chroma")
                return True
            
            if skin_id == 147001:
                log.debug(f"[UI] KDA Seraphine detected - has Forms instead of chromas")
                return True
            
            if skin_id in (147002, 147003):
                log.debug(f"[UI] KDA Seraphine form detected - considered as chroma")
                return True
            
            if skin_id == 234043:
                log.debug(f"[UI] Viego detected - has Forms instead of chromas")
                return True
            
            if skin_id in (234994, 234995, 234996, 234997, 234998, 234999):
                log.debug(f"[UI] Viego form detected - considered as chroma")
                return True
            
            if skin_id == 145070:
                log.debug(f"[UI] Risen Legend Kai'Sa detected - has HOL chroma instead of regular chromas")
                return True
            
            if skin_id == 145071:
                log.debug(f"[UI] Immortalized Legend Kai'Sa detected - treated as chroma of Risen Legend")
                return True
            
            if skin_id == 100001:
                log.debug(f"[UI] Risen Legend Kai'Sa HOL chroma detected - considered as chroma")
                return True
            
            if skin_id == 103085:
                log.debug(f"[UI] Risen Legend Ahri detected - has HOL chroma instead of regular chromas")
                return True
            
            if skin_id == 103086:
                log.debug(f"[UI] Immortalized Legend Ahri detected - treated as chroma of Risen Legend Ahri")
                return True
            
            if skin_id == 103087:
                log.debug(f"[UI] Form 2 Ahri detected - treated as chroma of Risen Legend Ahri")
                return True
            
            if skin_id == 88888:
                log.debug(f"[UI] Risen Legend Ahri HOL chroma detected - considered as chroma")
                return True
            
            if self.skin_scraper and self.skin_scraper.cache:
                if skin_id in self.skin_scraper.cache.chroma_id_map:
                    return True
            
            chromas = self.skin_scraper.get_chromas_for_skin(skin_id)
            return bool(chromas)
        except Exception as e:
            log.debug(f"[UI] Error checking chromas for skin {skin_id}: {e}")
            return False
    
    def _is_chroma_selection_for_same_base_skin(self, skin_id: int, skin_name: str, current_skin_id: Optional[int]) -> bool:
        try:
            if not current_skin_id:
                return False
            
            current_base_skin_id = current_skin_id
            chroma_id_map = self.skin_scraper.cache.chroma_id_map if self.skin_scraper and self.skin_scraper.cache else None
            if is_chroma_id(current_base_skin_id, chroma_id_map):
                current_base_skin_id = get_base_skin_id_for_chroma(current_base_skin_id, chroma_id_map)
                if current_base_skin_id is None:
                    return False
            
            if is_base_skin(skin_id, chroma_id_map):
                return False
            
            new_base_skin_id = get_base_skin_id_for_chroma(skin_id, chroma_id_map)
            if new_base_skin_id is None:
                return False
            
            is_same_base = current_base_skin_id == new_base_skin_id
            
            if is_same_base:
                log.debug(f"[UI] Detected chroma selection for same base skin: {current_base_skin_id} -> {skin_id}")
            
            return is_same_base
            
        except Exception as e:
            log.debug(f"[UI] Error checking chroma selection: {e}")
            return False
    
    def _show_chroma_ui(self, skin_id: int, skin_name: str, champion_name: str = None, champion_id: int = None):
        if self.chroma_ui:
            try:
                self.chroma_ui.show_for_skin(skin_id, skin_name, champion_name, champion_id)
                log.debug(f"[UI] ChromaUI shown for {skin_name}")
            except Exception as e:
                log.error(f"[UI] Error showing ChromaUI: {e}")
    
    def _hide_chroma_ui(self):
        if self.chroma_ui:
            try:
                self.chroma_ui.hide()
                log.debug("[UI] ChromaUI hidden")
            except Exception as e:
                log.debug(f"[UI] Error hiding ChromaUI: {e}")
