from pathlib import Path
from typing import Optional
from utils.core.logging import get_logger
from utils.core.paths import get_skins_dir

log = get_logger()


class ChromaPreviewManager:
    def __init__(self, db=None):
        self.skins_dir = get_skins_dir()
        self.db = db
    
    def get_preview_path(self, champion_name: str, skin_name: str, chroma_id: Optional[int] = None, skin_id: Optional[int] = None, champion_id: Optional[int] = None) -> Optional[Path]:
        log.info(f"[CHROMA] get_preview_path called with: champion='{champion_name}', skin='{skin_name}', chroma_id={chroma_id}, skin_id={skin_id}, champion_id={champion_id}")
        
        if not self.skins_dir.exists():
            log.warning(f"[CHROMA] Skins directory does not exist: {self.skins_dir}")
            return None
        
        try:
            if champion_id is None:
                log.warning("[CHROMA] No champion_id provided - required for path construction")
                return None
            
            champion_dir = self.skins_dir / str(champion_id)
            if not champion_dir.exists():
                log.warning(f"[CHROMA] Champion directory not found: {champion_dir}")
                return None
            
            if chroma_id is None or chroma_id == 0:
                if not skin_id:
                    log.warning("[CHROMA] No skin_id provided for base skin preview - UIA should have resolved this")
                    return None
                
                skin_dir = champion_dir / str(skin_id)
                if not skin_dir.exists():
                    log.warning(f"[CHROMA] Skin directory not found: {skin_dir}")
                    return None
                
                preview_path = skin_dir / f"{skin_id}.png"
                log.info(f"[CHROMA] Looking for base skin preview at: {preview_path}")
            else:
                if not skin_id:
                    log.warning("[CHROMA] No skin_id provided for chroma preview - UIA should have resolved this")
                    return None
                
                skin_dir = champion_dir / str(skin_id)
                if not skin_dir.exists():
                    log.warning(f"[CHROMA] Skin directory not found: {skin_dir}")
                    return None
                
                chroma_dir = skin_dir / str(chroma_id)
                if not chroma_dir.exists():
                    log.warning(f"[CHROMA] Chroma directory not found: {chroma_dir}")
                    return None
                
                preview_path = chroma_dir / f"{chroma_id}.png"
                log.info(f"[CHROMA] Looking for chroma preview at: {preview_path}")
            
            if preview_path.exists():
                log.info(f"[CHROMA] Found preview: {preview_path}")
                return preview_path
            else:
                log.warning(f"[CHROMA] Preview not found at: {preview_path}")
                return None
            
        except Exception as e:
            log.error(f"[CHROMA] Error building preview path: {e}")
            import traceback
            log.error(traceback.format_exc())
            return None
    

_preview_manager = None


def get_preview_manager(db=None) -> ChromaPreviewManager:
    global _preview_manager
    if _preview_manager is None:
        _preview_manager = ChromaPreviewManager(db)
    elif db is not None and _preview_manager.db is None:
        _preview_manager.db = db
    return _preview_manager
