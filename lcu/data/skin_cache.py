from typing import Dict, List, Optional


class ChampionSkinCache:
    def __init__(self):
        self.champion_id = None
        self.champion_name = None
        self.skins = []
        self.skin_id_map = {}
        self.skin_name_map = {}
        self.chroma_id_map = {}
    
    def clear(self):
        self.champion_id = None
        self.champion_name = None
        self.skins = []
        self.skin_id_map = {}
        self.skin_name_map = {}
        self.chroma_id_map = {}
    
    def is_loaded_for_champion(self, champion_id: int) -> bool:
        return self.champion_id == champion_id and bool(self.skins)
    
    def get_skin_by_id(self, skin_id: int) -> Optional[Dict]:
        return self.skin_id_map.get(skin_id)
    
    def get_skin_by_name(self, skin_name: str) -> Optional[Dict]:
        return self.skin_name_map.get(skin_name)
    
    @property
    def all_skins(self) -> List[Dict]:
        return self.skins.copy()
