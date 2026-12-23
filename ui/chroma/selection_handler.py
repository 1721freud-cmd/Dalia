from typing import Optional
from state import SharedState
from utils.core.logging import get_logger
from ui.handlers.historic_mode_handler import historic_custom_mod_affects_skin
from ui.handlers.randomization_handler import cancel_random_mode_for_selection
from ui.chroma.special_cases import ChromaSpecialCases

log = get_logger()


class ChromaSelectionHandler:
    def __init__(self, state: SharedState, skin_scraper=None, panel=None, current_skin_id: Optional[int] = None):
        self.state = state
        self.skin_scraper = skin_scraper
        self.panel = panel
        self.current_skin_id = current_skin_id
    
    def handle_selection(self, chroma_id: int, chroma_name: str):
        try:
            if ChromaSpecialCases.is_elementalist_form(chroma_id):
                self._handle_elementalist_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_mordekaiser_form(chroma_id):
                self._handle_mordekaiser_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_morgana_form(chroma_id):
                self._handle_morgana_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_sett_form(chroma_id):
                self._handle_sett_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_seraphine_form(chroma_id):
                self._handle_seraphine_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_viego_form(chroma_id):
                self._handle_viego_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_missfortune_form(chroma_id):
                self._handle_missfortune_form_selection(chroma_id, chroma_name)
            elif ChromaSpecialCases.is_hol_chroma(chroma_id):
                self._handle_hol_chroma_selection(chroma_id, chroma_name)
            elif chroma_id == 0 or chroma_id is None:
                self._handle_base_skin_selection()
            else:
                self._handle_regular_chroma_selection(chroma_id, chroma_name)
            
            self._safety_check_historic_mode()

            cancel_random_mode_for_selection(
                self.state, chroma_id, f"chroma selection (chromaId={chroma_id})"
            )
            
            self.state.pending_chroma_selection = False
        except Exception as e:
            log.error(f"[CHROMA] Error in selection callback: {e}")
            import traceback
            log.error(traceback.format_exc())
    
    def _current_base_skin_id(self) -> Optional[int]:
        if self.current_skin_id is None:
            return None
        return ChromaSpecialCases.get_base_skin_id_for_special(self.current_skin_id) or self.current_skin_id
    
    def _handle_elementalist_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Fake ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 99007:
            forms = ChromaSpecialCases.get_elementalist_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 99
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Elementalist form {chroma_id}")
            
            self._disable_historic_mode(f"Elementalist Lux form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using fake ID {chroma_id} for injection (not owned)")
    
    def _handle_mordekaiser_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Fake ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 82054:
            forms = ChromaSpecialCases.get_mordekaiser_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 82
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Mordekaiser form {chroma_id}")
            
            self._disable_historic_mode(f"Sahn Uzal Mordekaiser form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using fake ID {chroma_id} for injection (not owned)")
    
    def _handle_morgana_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Fake ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 25080:
            forms = ChromaSpecialCases.get_morgana_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 25
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Morgana form {chroma_id}")
            
            self._disable_historic_mode(f"Spirit Blossom Morgana form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using fake ID {chroma_id} for injection (not owned)")
    
    def _handle_sett_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Real ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 875066:
            forms = ChromaSpecialCases.get_sett_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 875
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Sett form {chroma_id}")
            
            self._disable_historic_mode(f"Radiant Sett form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using real ID {chroma_id} for injection (not owned)")
    
    def _handle_seraphine_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Real ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 147001:
            forms = ChromaSpecialCases.get_seraphine_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 147
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Seraphine form {chroma_id}")
            
            self._disable_historic_mode(f"KDA Seraphine form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using real ID {chroma_id} for injection (not owned)")
    
    def _handle_viego_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Real ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 234043:
            forms = ChromaSpecialCases.get_viego_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 234
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Viego form {chroma_id}")
            
            self._disable_historic_mode(f"Viego form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using real ID {chroma_id} for injection (not owned)")
    
    def _handle_missfortune_form_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Form selected: {chroma_name} (Real ID: {chroma_id})")
        
        form_data = None
        if self._current_base_skin_id() == 21016:
            forms = ChromaSpecialCases.get_missfortune_forms()
            for form in forms:
                if form['id'] == chroma_id:
                    form_data = form
                    break
        
        if form_data:
            self.state.selected_form_path = form_data['form_path']
            self.state.selected_chroma_id = chroma_id
            
            self.state.last_hovered_skin_id = chroma_id
            
            if self.state.is_swiftplay_mode:
                champion_id = 21
                self.state.swiftplay_skin_tracking[champion_id] = chroma_id
                log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> Miss Fortune form {chroma_id}")
            
            self._disable_historic_mode(f"Gun Goddess Miss Fortune form selection (formId={chroma_id})")
            
            if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
                base_skin_name = self.panel.current_skin_name
                form_skin_name = f"{base_skin_name} {chroma_name}"
                self.state.last_hovered_skin_key = form_skin_name
                log.debug(f"[CHROMA] Form skin name: {form_skin_name}")
                log.debug(f"[CHROMA] Form path: {form_data['form_path']}")
                log.debug(f"[CHROMA] Using real ID {chroma_id} for injection (not owned)")
    
    def _handle_hol_chroma_selection(self, chroma_id: int, chroma_name: str):
        if chroma_id == 145071:
            log.info(f"[CHROMA] HOL chroma selected: {chroma_name} (Real ID: {chroma_id})")
            target_skin_id = 145071
        elif chroma_id == 103086:
            log.info(f"[CHROMA] Ahri HOL chroma selected: {chroma_name} (Real ID: {chroma_id})")
            target_skin_id = 103086
        elif chroma_id == 103087:
            log.info(f"[CHROMA] Ahri Form 2 selected: {chroma_name} (Real ID: {chroma_id})")
            target_skin_id = 103087
        else:
            return
        
        self.state.selected_chroma_id = chroma_id
        self.state.last_hovered_skin_id = target_skin_id
        
        if self.state.is_swiftplay_mode:
            from utils.core.utilities import get_champion_id_from_skin_id
            champion_id = get_champion_id_from_skin_id(target_skin_id)
            self.state.swiftplay_skin_tracking[champion_id] = chroma_id
            log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> HOL chroma {chroma_id}")
        
        self._disable_historic_mode(f"HOL chroma selection (chromaId={chroma_id})")
        
        if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
            base_skin_name = self.panel.current_skin_name
            hol_skin_name = f"{base_skin_name} {chroma_name}"
            self.state.last_hovered_skin_key = hol_skin_name
            log.debug(f"[CHROMA] HOL skin name: {hol_skin_name}")
            log.debug(f"[CHROMA] HOL skin ID: {target_skin_id}")
            log.debug(f"[CHROMA] Using real ID {chroma_id} for injection (not owned)")
    
    def _handle_base_skin_selection(self):
        log.info(f"[CHROMA] Base skin selected")
        self.state.selected_chroma_id = None
        
        if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
            english_skin_name = self.panel.current_skin_name
            if self.skin_scraper and self.skin_scraper.cache.is_loaded_for_champion(self.state.locked_champ_id):
                skin_data = self.skin_scraper.cache.get_skin_by_id(self.current_skin_id)
                if skin_data:
                    english_skin_name = skin_data.get('skinName', '')
            
            self.state.last_hovered_skin_key = english_skin_name
            log.debug(f"[CHROMA] Reset last_hovered_skin_key to: {self.state.last_hovered_skin_key}")
        
        if self.state.is_swiftplay_mode and self.current_skin_id:
            from utils.core.utilities import get_champion_id_from_skin_id
            champion_id = get_champion_id_from_skin_id(self.current_skin_id)
            self.state.swiftplay_skin_tracking[champion_id] = self.current_skin_id
            log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> base skin {self.current_skin_id}")
        
        log.info(f"[CHROMA] Reset to base skin ID: {self.current_skin_id}")
    
    def _handle_regular_chroma_selection(self, chroma_id: int, chroma_name: str):
        log.info(f"[CHROMA] Chroma selected: {chroma_name} (ID: {chroma_id})")
        self.state.selected_chroma_id = chroma_id
        
        self.state.last_hovered_skin_id = chroma_id
        
        if self.state.is_swiftplay_mode:
            from utils.core.utilities import get_champion_id_from_skin_id
            champion_id = get_champion_id_from_skin_id(chroma_id)
            self.state.swiftplay_skin_tracking[champion_id] = chroma_id
            log.info(f"[CHROMA] Updated Swiftplay tracking: champion {champion_id} -> skin {chroma_id}")
        
        self._disable_historic_mode(f"chroma selection (chromaId={chroma_id})")
        
        if hasattr(self.panel, 'current_skin_name') and self.panel.current_skin_name:
            base_skin_name = self.panel.current_skin_name
            
            words = base_skin_name.split()
            clean_words = []
            for word in words:
                if not word.isdigit():
                    clean_words.append(word)
                else:
                    if len(word) >= 5:
                        break
                    else:
                        clean_words.append(word)
            
            base_skin_name = ' '.join(clean_words)
            
            english_skin_name = base_skin_name
            if self.skin_scraper and self.skin_scraper.cache.is_loaded_for_champion(self.state.locked_champ_id):
                skin_data = self.skin_scraper.cache.get_skin_by_id(self.current_skin_id)
                if skin_data:
                    english_skin_name = skin_data.get('skinName', '')
            
            self.state.last_hovered_skin_key = f"{english_skin_name} {chroma_id}"
            log.debug(f"[CHROMA] Updated last_hovered_skin_key to: {self.state.last_hovered_skin_key}")
        
        log.info(f"[CHROMA] Updated last_hovered_skin_id from {self.current_skin_id} to {chroma_id}")
    
    def _disable_historic_mode(self, reason: str):
        if not self.state.historic_mode_active:
            return

        selected_skin_id = getattr(self.state, "last_hovered_skin_id", None)
        if historic_custom_mod_affects_skin(self.state, selected_skin_id):
            log.debug(
                "[HISTORIC] Keeping custom-mod history active for selected "
                "skin/chroma %s (%s)",
                selected_skin_id,
                reason,
            )
            return

        self.state.historic_mode_active = False
        self.state.historic_skin_id = None
        log.info(f"[HISTORIC] Historic mode DISABLED due to {reason}")

        try:
            if self.state and hasattr(self.state, "ui_skin_thread") and self.state.ui_skin_thread:
                self.state.ui_skin_thread._broadcast_historic_state()
        except Exception as e:
            log.debug(f"[CHROMA] Failed to broadcast historic state: {e}")


    def _safety_check_historic_mode(self):
        try:
            if (
                self.state.historic_mode_active
                and self.state.locked_champ_id is not None
                and self.state.last_hovered_skin_id is not None
            ):
                base_skin_id = self.state.locked_champ_id * 1000
                selected_skin_id = self.state.last_hovered_skin_id
                if (
                    selected_skin_id != base_skin_id
                    and not historic_custom_mod_affects_skin(self.state, selected_skin_id)
                ):
                    self.state.historic_mode_active = False
                    self.state.historic_skin_id = None
                    log.info(f"[HISTORIC] Historic mode DISABLED due to chroma selection (selectedId={selected_skin_id} vs baseId={base_skin_id})")

                    try:
                        if self.state and hasattr(self.state, "ui_skin_thread") and self.state.ui_skin_thread:
                            self.state.ui_skin_thread._broadcast_historic_state()
                    except Exception as e:
                        log.debug(f"[CHROMA] Failed to broadcast historic state in safety check: {e}")
        except Exception as e:
            log.debug(f"[CHROMA] Error disabling historic mode: {e}")
