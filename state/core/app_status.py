from utils.core.logging import get_logger
from utils.core.paths import get_skins_dir

log = get_logger()


class AppStatus:
    def __init__(self, tray_manager=None):
        self.tray_manager = tray_manager
        self._skins_downloaded = False
        self._previews_downloaded = False
        self._download_process_complete = False
        self._last_status = None
        self._last_update_time = 0
        
    def check_previews_downloaded(self) -> bool:
        try:
            skins_dir = get_skins_dir()
            if not skins_dir.exists():
                return False
            
            return next(skins_dir.rglob("*.png"), None) is not None
        except Exception as e:
            log.debug(f"Failed to check previews directory: {e}")
            return False
    
    def check_skins_downloaded(self) -> bool:
        try:
            skins_dir = get_skins_dir()
            
            if not skins_dir.exists():
                return False
            
            champion_dirs = [d for d in skins_dir.iterdir() if d.is_dir()]
            if not champion_dirs:
                return False
            
            for champion_dir in champion_dirs:
                for skin_dir in champion_dir.iterdir():
                    if not skin_dir.is_dir():
                        continue
                    
                    try:
                        int(skin_dir.name)
                        
                        skin_zip = skin_dir / f"{skin_dir.name}.zip"
                        skin_fantome = skin_dir / f"{skin_dir.name}.fantome"
                        if skin_zip.exists() or skin_fantome.exists():
                            return True

                        for chroma_dir in skin_dir.iterdir():
                            if chroma_dir.is_dir():
                                try:
                                    int(chroma_dir.name)
                                    chroma_zip = chroma_dir / f"{chroma_dir.name}.zip"
                                    chroma_fantome = chroma_dir / f"{chroma_dir.name}.fantome"
                                    if chroma_zip.exists() or chroma_fantome.exists():
                                        return True
                                except ValueError:
                                    continue
                    except ValueError:
                        continue
            
            return False
        except Exception as e:
            log.debug(f"Failed to check skins directory: {e}")
            return False
    
    
    def update_status(self, force=False):
        import time
        
        current_time = time.time()
        if not force and (current_time - self._last_update_time) < 1.0:
            return
        
        self._last_update_time = current_time
        
        self._skins_downloaded = self.check_skins_downloaded()
        self._previews_downloaded = self.check_previews_downloaded()
        
        
        all_ready = (self._skins_downloaded and self._previews_downloaded and self._download_process_complete)
        
        if all_ready:
            current_status = "unlocked"
        else:
            current_status = "locked"
        
        if current_status != self._last_status or force:
            self._last_status = current_status
            
            if self.tray_manager:
                self.tray_manager.set_status(current_status)
            
            separator = "=" * 80
            if all_ready:
                log.info(separator)
                log.info("APP STATUS: READY")
                log.info(separator)
            else:
                log.info(separator)
                log.info("APP STATUS: STARTING")
                log.info(f"   Skins: {'Downloaded' if self._skins_downloaded else 'Pending'}")
                log.info(f"   Previews: {'Downloaded' if self._previews_downloaded else 'Pending'}")
                log.info(separator)
    
    def mark_skins_downloaded(self):
        self._skins_downloaded = True
        self.update_status(force=True)
    
    def mark_previews_downloaded(self):
        self._previews_downloaded = True
        self.update_status(force=True)
    
    def mark_download_process_complete(self):
        self._download_process_complete = True
        self.update_status(force=True)
    
    
    def get_status_summary(self) -> dict:
        return {
            'skins_downloaded': self._skins_downloaded,
            'previews_downloaded': self._previews_downloaded,
            'all_ready': (self._skins_downloaded and self._previews_downloaded)
        }
    
    @property
    def is_ready(self) -> bool:
        return (self._skins_downloaded and self._previews_downloaded)
