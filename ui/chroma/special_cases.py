from typing import List, Dict, Optional
from utils.core.logging import get_logger

log = get_logger()


class ChromaSpecialCases:
    @staticmethod
    def get_elementalist_forms() -> List[Dict]:
        forms = [
            {'id': 99991, 'name': 'Air', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Air.zip'},
            {'id': 99992, 'name': 'Dark', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Dark.zip'},
            {'id': 99993, 'name': 'Ice', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Ice.zip'},
            {'id': 99994, 'name': 'Magma', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Magma.zip'},
            {'id': 99995, 'name': 'Mystic', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Mystic.zip'},
            {'id': 99996, 'name': 'Nature', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Nature.zip'},
            {'id': 99997, 'name': 'Storm', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Storm.zip'},
            {'id': 99998, 'name': 'Water', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Lux Elementalist Water.zip'},
            {'id': 99999, 'name': 'Fire', 'colors': [], 'is_owned': False, 'form_path': 'Lux/Forms/Elementalist Lux Fire.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Elementalist Lux Forms with fake IDs (99991-99999)")
        return forms
    
    @staticmethod
    def get_mordekaiser_forms() -> List[Dict]:
        forms = [
            {'id': 82998, 'name': 'Form 1', 'colors': [], 'is_owned': False, 'form_path': 'Mordekaiser/Forms/Sahn Uzal Mordekaiser Form 1.zip'},
            {'id': 82999, 'name': 'Form 2', 'colors': [], 'is_owned': False, 'form_path': 'Mordekaiser/Forms/Sahn Uzal Mordekaiser Form 2.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Sahn Uzal Mordekaiser Forms with real IDs (82998, 82999)")
        return forms
    
    @staticmethod
    def get_morgana_forms() -> List[Dict]:
        forms = [
            {'id': 25999, 'name': 'Form 1', 'colors': [], 'is_owned': False, 'form_path': 'Morgana/Forms/Spirit Blossom Morgana Form 1.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Spirit Blossom Morgana Forms with real ID (25999)")
        return forms
    
    @staticmethod
    def get_sett_forms() -> List[Dict]:
        forms = [
            {'id': 875998, 'name': 'Form 2', 'colors': [], 'is_owned': False, 'form_path': 'Sett/Forms/Radiant Sett Form 2.zip'},
            {'id': 875999, 'name': 'Form 3', 'colors': [], 'is_owned': False, 'form_path': 'Sett/Forms/Radiant Sett Form 3.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Radiant Sett Forms with real IDs (875998, 875999)")
        return forms
    
    @staticmethod
    def get_seraphine_forms() -> List[Dict]:
        forms = [
            {'id': 147002, 'name': 'Form 1', 'colors': [], 'is_owned': False, 'form_path': 'Seraphine/Forms/KDA Seraphine Form 1.zip'},
            {'id': 147003, 'name': 'Form 2', 'colors': [], 'is_owned': False, 'form_path': 'Seraphine/Forms/KDA Seraphine Form 2.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} KDA Seraphine Forms with real IDs (147002, 147003)")
        return forms
    
    @staticmethod
    def get_viego_forms() -> List[Dict]:
        forms = [
            {'id': 234994, 'name': 'Form 2', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 2.zip'},
            {'id': 234995, 'name': 'Form 3', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 3.zip'},
            {'id': 234996, 'name': 'Form 4', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 4.zip'},
            {'id': 234997, 'name': 'Form 5', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 5.zip'},
            {'id': 234998, 'name': 'Form 6', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 6.zip'},
            {'id': 234999, 'name': 'Form 7', 'colors': [], 'is_owned': False, 'form_path': 'Viego/Forms/Viego Form 7.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Viego Forms with real IDs (234994-234999)")
        return forms
    
    @staticmethod
    def get_missfortune_forms() -> List[Dict]:
        forms = [
            {'id': 21997, 'name': 'Zero Hour', 'colors': [], 'is_owned': False, 'form_path': 'MissFortune/Forms/Gun Goddess Miss Fortune Zero Hour.zip'},
            {'id': 21998, 'name': 'Royal Arms', 'colors': [], 'is_owned': False, 'form_path': 'MissFortune/Forms/Gun Goddess Miss Fortune Royal Arms.zip'},
            {'id': 21999, 'name': 'Starswarm', 'colors': [], 'is_owned': False, 'form_path': 'MissFortune/Forms/Gun Goddess Miss Fortune Starswarm.zip'},
        ]
        log.debug(f"[CHROMA] Created {len(forms)} Gun Goddess Miss Fortune Forms with real IDs (21997-21999)")
        return forms
    
    @staticmethod
    def get_hol_chromas() -> List[Dict]:
        chromas = [
            {'id': 145071, 'skinId': 145070, 'name': 'Immortalized Legend', 'colors': [], 'is_owned': False},
        ]
        log.debug(f"[CHROMA] Created {len(chromas)} Risen Legend Kai'Sa HOL chromas with real skin ID (145071)")
        return chromas
    
    @staticmethod
    def get_ahri_hol_chromas() -> List[Dict]:
        chromas = [
            {'id': 103086, 'skinId': 103085, 'name': 'Immortalized Legend', 'colors': [], 'is_owned': False},
            {'id': 103087, 'skinId': 103085, 'name': 'Form 2', 'colors': [], 'is_owned': False},
        ]
        log.debug(f"[CHROMA] Created {len(chromas)} Risen Legend Ahri HOL chromas with real skin IDs (103086, 103087)")
        return chromas
    
    @staticmethod
    def is_elementalist_form(chroma_id: int) -> bool:
        return 99991 <= chroma_id <= 99999
    
    @staticmethod
    def is_mordekaiser_form(chroma_id: int) -> bool:
        return chroma_id in (82998, 82999)
    
    @staticmethod
    def is_morgana_form(chroma_id: int) -> bool:
        return chroma_id == 25999
    
    @staticmethod
    def is_sett_form(chroma_id: int) -> bool:
        return chroma_id in (875998, 875999)
    
    @staticmethod
    def is_seraphine_form(chroma_id: int) -> bool:
        return chroma_id in (147002, 147003)
    
    @staticmethod
    def is_viego_form(chroma_id: int) -> bool:
        return chroma_id in (234994, 234995, 234996, 234997, 234998, 234999)
    
    @staticmethod
    def is_missfortune_form(chroma_id: int) -> bool:
        return chroma_id in (21997, 21998, 21999)
    
    @staticmethod
    def is_hol_chroma(chroma_id: int) -> bool:
        return chroma_id in (145071, 103086, 103087)
    
    @staticmethod
    def get_chromas_for_special_skin(skin_id: int) -> Optional[List[Dict]]:
        if skin_id == 99007:
            return ChromaSpecialCases.get_elementalist_forms()
        
        elif skin_id == 82054:
            return ChromaSpecialCases.get_mordekaiser_forms()
        
        elif skin_id == 25080:
            return ChromaSpecialCases.get_morgana_forms()
        
        elif skin_id == 875066:
            return ChromaSpecialCases.get_sett_forms()
        
        elif skin_id in (875998, 875999):
            return ChromaSpecialCases.get_sett_forms()
        
        elif skin_id == 147001:
            return ChromaSpecialCases.get_seraphine_forms()
        
        elif skin_id in (147002, 147003):
            return ChromaSpecialCases.get_seraphine_forms()
        
        elif skin_id == 234043:
            return ChromaSpecialCases.get_viego_forms()
        
        elif skin_id in (234994, 234995, 234996, 234997, 234998, 234999):
            return ChromaSpecialCases.get_viego_forms()
        
        elif skin_id == 21016:
            return ChromaSpecialCases.get_missfortune_forms()
        
        elif skin_id in (21997, 21998, 21999):
            return ChromaSpecialCases.get_missfortune_forms()
        
        elif skin_id == 145070:
            return ChromaSpecialCases.get_hol_chromas()
        
        elif skin_id == 145071:
            return ChromaSpecialCases.get_hol_chromas()
        
        elif skin_id == 103085:
            return ChromaSpecialCases.get_ahri_hol_chromas()
        
        elif skin_id == 103086:
            return ChromaSpecialCases.get_ahri_hol_chromas()
        
        elif skin_id == 103087:
            return ChromaSpecialCases.get_ahri_hol_chromas()
        
        return None
    
    @staticmethod
    def get_base_skin_id_for_special(chroma_id: int) -> Optional[int]:
        if ChromaSpecialCases.is_elementalist_form(chroma_id):
            return 99007
        
        if ChromaSpecialCases.is_mordekaiser_form(chroma_id):
            return 82054
        
        if ChromaSpecialCases.is_morgana_form(chroma_id):
            return 25080
        
        if ChromaSpecialCases.is_sett_form(chroma_id):
            return 875066
        
        if ChromaSpecialCases.is_seraphine_form(chroma_id):
            return 147001
        
        if ChromaSpecialCases.is_viego_form(chroma_id):
            return 234043
        
        if ChromaSpecialCases.is_missfortune_form(chroma_id):
            return 21016
        
        if chroma_id == 21016:
            return 21016
        
        if chroma_id == 145071:
            return 145070
        
        if chroma_id == 103086:
            return 103085
        
        if chroma_id == 103087:
            return 103085
        
        return None
