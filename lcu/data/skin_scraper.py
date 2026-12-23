from threading import Lock
from typing import Optional, Dict, List, Tuple

from config import LCU_SKIN_SCRAPER_TIMEOUT_S, SKIN_NAME_MIN_SIMILARITY
from utils.core.logging import get_logger

from .skin_cache import ChampionSkinCache

log = get_logger()


class LCUSkinScraper:
    def __init__(self, lcu_client):
        self.lcu = lcu_client
        self.cache = ChampionSkinCache()
        self._cache_lock = Lock()
        self._request_generation = 0
        self._requested_champion_id = None
    
    def scrape_champion_skins(self, champion_id: int, force_refresh: bool = False) -> bool:
        with self._cache_lock:
            if champion_id != self._requested_champion_id or force_refresh:
                self._request_generation += 1
                self._requested_champion_id = champion_id
            generation = self._request_generation
            if not force_refresh and self.cache.is_loaded_for_champion(champion_id):
                log.debug(f"[LCU-SCRAPER] Champion {champion_id} skins already cached ({len(self.cache.skins)} skins)")
                return True
            self.cache = ChampionSkinCache()
        
        log.info(f"[LCU-SCRAPER] Scraping skins for champion ID {champion_id}...")
        
        endpoints = [
            f"/lol-game-data/assets/v1/champions/{champion_id}.json",
            f"/lol-champions/v1/inventories/scouting/champions/{champion_id}",
        ]
        
        champ_data = None
        for endpoint in endpoints:
            try:
                data = self.lcu.get(endpoint, timeout=LCU_SKIN_SCRAPER_TIMEOUT_S)
                if data and isinstance(data, dict) and 'skins' in data:
                    champ_data = data
                    log.debug(f"[LCU-SCRAPER] Successfully fetched data from {endpoint}")
                    break
            except Exception as e:
                log.debug(f"[LCU-SCRAPER] Failed to fetch from {endpoint}: {e}")
                continue
        
        if not champ_data:
            log.warning(f"[LCU-SCRAPER] Failed to scrape skins for champion {champion_id}")
            return False
        
        cache = ChampionSkinCache()
        cache.champion_id = champion_id
        cache.champion_name = champ_data.get('name', f'Champion{champion_id}')
        
        raw_skins = champ_data.get('skins', [])
        
        for skin in raw_skins:
            skin_id = skin.get('id')
            localized_skin_name = skin.get('name', '')
            
            if skin_id is None or not localized_skin_name:
                continue
            
            english_skin_name = localized_skin_name
            
            raw_chromas = skin.get('chromas', [])
            chroma_details = []
            
            for chroma in raw_chromas:
                chroma_id = chroma.get('id')
                localized_chroma_name = chroma.get('name', '')
                
                if chroma_id is None:
                    continue
                
                chroma_name = localized_chroma_name
                
                colors = chroma.get('colors', [])
                chroma_path = chroma.get('chromaPath', '')
                
                chroma_info = {
                    'id': chroma_id,
                    'name': chroma_name,
                    'colors': colors,
                    'chromaPath': chroma_path,
                    'skinId': skin_id
                }
                
                chroma_details.append(chroma_info)
                cache.chroma_id_map[chroma_id] = chroma_info
            
            skin_data = {
                'skinId': skin_id,
                'championId': champion_id,
                'skinName': english_skin_name,
                'isBase': skin.get('isBase', False),
                'chromas': len(raw_chromas),
                'chromaDetails': chroma_details,
                'num': skin.get('num', 0)
            }
            
            cache.skins.append(skin_data)
            cache.skin_id_map[skin_id] = skin_data
            cache.skin_name_map[english_skin_name] = skin_data
        
        with self._cache_lock:
            if generation != self._request_generation:
                return self.cache.is_loaded_for_champion(champion_id)
            self.cache = cache

        log.info(f"[LCU-SCRAPER] Scraped {len(cache.skins)} skins for {cache.champion_name} (ID: {champion_id})")
        
        if cache.skins:
            log.debug(f"[LCU-SCRAPER] Sample skins:")
            for skin in cache.skins[:3]:
                log.debug(f"  - {skin['skinName']} (ID: {skin['skinId']})")
        
        return True
    
    def find_skin_by_text(self, text: str, use_levenshtein: bool = True) -> Optional[Tuple[int, str, float]]:
        cache = self.cache
        if not text or not cache.skins:
            return None

        from utils.core.normalization import levenshtein_distance

        import re
        candidates = [text]
        stripped = re.sub(r"\s*(?:\([^)]*\)|–\s*'{0,2}[^']+'{0,2})\s*$", "", text)
        if stripped != text:
            candidates.append(stripped)

        for candidate in candidates:
            exact_match = cache.get_skin_by_name(candidate)
            if exact_match:
                return (exact_match['skinId'], exact_match['skinName'], 1.0)

        if not use_levenshtein:
            return None

        best_match = None
        best_distance = float('inf')
        best_similarity = 0.0

        for skin in cache.skins:
            skin_name = skin['skinName']

            for candidate in candidates:
                distance = levenshtein_distance(candidate, skin_name)
                max_len = max(len(candidate), len(skin_name))
                similarity = 1.0 - (distance / max_len) if max_len > 0 else 0.0

                if distance < best_distance:
                    best_distance = distance
                    best_similarity = similarity
                    best_match = skin

        if best_match and best_similarity >= SKIN_NAME_MIN_SIMILARITY:
            return (best_match['skinId'], best_match['skinName'], best_similarity)

        if best_match:
            log.debug(
                "[LCU-SCRAPER] Rejected weak skin-name match '%s' -> '%s' "
                "(similarity=%.4f < %.4f)",
                text,
                best_match['skinName'],
                best_similarity,
                SKIN_NAME_MIN_SIMILARITY,
            )

        return None
    
    @property
    def cached_champion_name(self) -> Optional[str]:
        return self.cache.champion_name
    
    @property
    def cached_champion_id(self) -> Optional[int]:
        return self.cache.champion_id
    
    def get_chromas_for_skin(self, skin_id: int) -> Optional[list]:
        skin_data = self.cache.get_skin_by_id(skin_id)
        if skin_data:
            return skin_data.get('chromaDetails', [])
        return None
    
    def get_chroma_by_id(self, chroma_id: int) -> Optional[dict]:
        return self.cache.chroma_id_map.get(chroma_id)
