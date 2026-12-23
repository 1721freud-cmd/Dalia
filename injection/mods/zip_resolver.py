from pathlib import Path
from typing import Optional

from utils.core.logging import get_logger, log_success

log = get_logger()

SKIN_EXTENSIONS = ('.zip', '.fantome')


def _find_by_extensions(base: Path, stem: str) -> Optional[Path]:
    for ext in SKIN_EXTENSIONS:
        candidate = base / f"{stem}{ext}"
        if candidate.exists():
            return candidate
    return None


def _rglob_by_extensions(base: Path, pattern_stem: str) -> Optional[Path]:
    for ext in SKIN_EXTENSIONS:
        matches = list(base.rglob(f"**/{pattern_stem}{ext}"))
        if matches:
            return matches[0]
    return None


class ZipResolver:
    def __init__(self, zips_dir: Path):
        self.zips_dir = zips_dir
        self.zips_dir.mkdir(parents=True, exist_ok=True)
    
    def resolve_zip(self, zip_arg: str, chroma_id: int = None, skin_name: str = None, champion_name: str = None, champion_id: int = None) -> Optional[Path]:
        log.debug(f"[INJECT] Resolving zip for: '{zip_arg}' (chroma_id: {chroma_id}, skin_name: {skin_name})")
        cand = Path(zip_arg)
        if cand.exists():
            return cand

        if zip_arg.startswith('skin_'):
            skin_id = int(zip_arg.split('_')[1])
            if not champion_id:
                log.warning(f"[INJECT] No champion_id provided for skin ID: {skin_id}")
                return None
            
            if chroma_id is not None:
                return self._resolve_chroma_by_id(champion_id, chroma_id)
            
            skin_dir = self.zips_dir / str(champion_id) / str(skin_id)
            found = _find_by_extensions(skin_dir, str(skin_id))
            if found:
                log.debug(f"[INJECT] Found skin: {found}")
                return found
            else:
                log.debug(f"[INJECT] Base skin not found, checking if {skin_id} is a chroma...")
                return self._resolve_chroma_by_id(champion_id, skin_id)
        
        elif zip_arg.startswith('chroma_'):
            chroma_id = int(zip_arg.split('_')[1])
            if not champion_id:
                log.warning(f"[INJECT] No champion_id provided for chroma ID: {chroma_id}")
                return None
            
            return self._resolve_chroma_by_id(champion_id, chroma_id)

        if chroma_id is None and skin_name:
            if not champion_id:
                log.warning(f"[INJECT] No champion_id provided for skin lookup: {skin_name}")
                return None
            
            log.warning(f"[INJECT] No skin_id provided for skin '{skin_name}' - UIA should have resolved this")
            return None

        if chroma_id is not None:
            if 99991 <= chroma_id <= 99999:
                return self._resolve_elementalist_lux_form(chroma_id)
            
            if chroma_id in (82998, 82999):
                return self._resolve_mordekaiser_form(chroma_id)
            
            if chroma_id == 25999:
                return self._resolve_morgana_form(chroma_id)
            
            if chroma_id in (875998, 875999):
                return self._resolve_sett_form(chroma_id)
            
            if chroma_id in (147002, 147003):
                return self._resolve_seraphine_form(chroma_id)
            
            if chroma_id in (21997, 21998, 21999):
                return self._resolve_missfortune_form(chroma_id)
            
            if not champion_id:
                log.warning(f"[INJECT] No champion_id provided for chroma lookup: {chroma_id}")
                return None
            
            return self._resolve_chroma_by_id(champion_id, chroma_id)

        log.warning(f"[INJECT] Base skin lookup by name not fully implemented for new structure: {zip_arg}")
        return None
    
    def _resolve_chroma_by_id(self, champion_id: int, chroma_id: int) -> Optional[Path]:
        champion_dir = self.zips_dir / str(champion_id)
        if not champion_dir.exists():
            log.warning(f"[INJECT] Champion directory not found: {champion_dir}")
            return None
        
        for skin_dir in champion_dir.iterdir():
            if not skin_dir.is_dir():
                continue
            
            try:
                int(skin_dir.name)
                
                chroma_dir = skin_dir / str(chroma_id)
                if chroma_dir.exists():
                    found = _find_by_extensions(chroma_dir, str(chroma_id))
                    if found:
                        log_success(log, f"Found chroma: {found.name}", "")
                        return found
            except ValueError:
                continue
        
        log.warning(f"[INJECT] Chroma {chroma_id} not found in any skin directory for champion {champion_id}")
        return None
    
    def _resolve_elementalist_lux_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected Elementalist Lux form fake ID: {chroma_id}")
        
        form_names = {
            99991: 'Air',
            99992: 'Dark', 
            99993: 'Ice',
            99994: 'Magma',
            99995: 'Mystic',
            99996: 'Nature',
            99997: 'Storm',
            99998: 'Water',
            99999: 'Fire'
        }
        
        form_name = form_names.get(chroma_id, 'Unknown')
        log.info(f"[INJECT] Looking for Elementalist Lux {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"Lux Elementalist {form_name}")
        if found:
            log_success(log, f"Found Elementalist Lux {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] Elementalist Lux {form_name} form file not found")
        return None
    
    def _resolve_mordekaiser_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected Sahn Uzal Mordekaiser form ID: {chroma_id}")
        
        form_names = {
            82998: 'Form 1',
            82999: 'Form 2'
        }
        
        form_name = form_names.get(chroma_id, 'Unknown')
        log.info(f"[INJECT] Looking for Sahn Uzal Mordekaiser {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"Sahn Uzal Mordekaiser {form_name}")
        if found:
            log_success(log, f"Found Sahn Uzal Mordekaiser {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] Sahn Uzal Mordekaiser {form_name} form file not found")
        return None
    
    def _resolve_morgana_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected Spirit Blossom Morgana form ID: {chroma_id}")
        
        form_name = 'Form 1' if chroma_id == 25999 else 'Unknown'
        log.info(f"[INJECT] Looking for Spirit Blossom Morgana {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"Spirit Blossom Morgana {form_name}")
        if found:
            log_success(log, f"Found Spirit Blossom Morgana {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] Spirit Blossom Morgana {form_name} form file not found")
        return None
    
    def _resolve_sett_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected Radiant Sett form ID: {chroma_id}")
        
        form_names = {
            875998: 'Form 2',
            875999: 'Form 3'
        }
        
        form_name = form_names.get(chroma_id, 'Unknown')
        log.info(f"[INJECT] Looking for Radiant Sett {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"Radiant Sett {form_name}")
        if found:
            log_success(log, f"Found Radiant Sett {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] Radiant Sett {form_name} form file not found")
        return None
    
    def _resolve_seraphine_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected KDA Seraphine form ID: {chroma_id}")
        
        form_names = {
            147002: 'Form 1',
            147003: 'Form 2'
        }
        
        form_name = form_names.get(chroma_id, 'Unknown')
        log.info(f"[INJECT] Looking for KDA Seraphine {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"KDA Seraphine {form_name}")
        if found:
            log_success(log, f"Found KDA Seraphine {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] KDA Seraphine {form_name} form file not found")
        return None
    
    def _resolve_missfortune_form(self, chroma_id: int) -> Optional[Path]:
        log.info(f"[INJECT] Detected Gun Goddess Miss Fortune form ID: {chroma_id}")
        
        form_names = {
            21997: 'Zero Hour',
            21998: 'Royal Arms',
            21999: 'Starswarm'
        }
        
        form_name = form_names.get(chroma_id, 'Unknown')
        log.info(f"[INJECT] Looking for Gun Goddess Miss Fortune {form_name} form")
        
        found = _rglob_by_extensions(self.zips_dir, f"Gun Goddess Miss Fortune {form_name}")
        if found:
            log_success(log, f"Found Gun Goddess Miss Fortune {form_name} form: {found.name}", "✨")
            return found
        log.warning(f"[INJECT] Gun Goddess Miss Fortune {form_name} form file not found")
        return None
