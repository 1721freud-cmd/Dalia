import os
from pathlib import Path
from typing import Callable, Optional, Dict
from utils.core.logging import get_logger
from utils.core.paths import get_classic_skins_dir, get_skins_dir, get_user_data_dir
from utils.core.safe_extract import join_within

log = get_logger()

ProgressCallback = Callable[[int, Optional[str]], None]


class RepoDownloader:
    def __init__(
        self,
        target_dir: Path = None,
        progress_callback: Optional[ProgressCallback] = None,
    ):
        self.target_dir = Path(os.path.abspath(target_dir or get_skins_dir()))
        self.progress_callback = progress_callback

        self.classic_dir = Path(os.path.abspath(get_classic_skins_dir() if target_dir is None else self.target_dir.parent / "classic"))
        self.resources_dir = Path(os.path.abspath((get_user_data_dir() if target_dir is None else self.target_dir.parent) / "resources"))
    
    def _emit_progress(self, percent: float, message: Optional[str] = None):
        if not self.progress_callback:
            return
        bounded = max(0.0, min(percent, 100.0))
        self.progress_callback(int(bounded), message)

    def _resolve_local_path(self, repo_path: str) -> Optional[Path]:
        if repo_path.startswith('skins/'):
            base_dir, relative = self.target_dir, repo_path[len('skins/'):]
        elif repo_path.startswith('classic/'):
            base_dir, relative = self.classic_dir, repo_path[len('classic/'):]
        elif repo_path.startswith('resources/'):
            base_dir, relative = self.resources_dir, repo_path[len('resources/'):]
        else:
            return None
        local_path = join_within(base_dir, relative)
        if local_path is None:
            log.warning(f"Skipping repository path outside the target folder: {repo_path}")
        return local_path

    def sync_from_manifest(self) -> Optional[bool]:
        from utils.download.skin_sync import SkinSync

        sync = SkinSync(
            resolve=self._resolve_local_path,
            roots=[self.target_dir, self.classic_dir, self.resources_dir],
            state_dir=self.target_dir,
            progress=self._emit_progress,
        )
        result = sync.run()
        return None if result is None else result.complete

    def download_incremental_updates(self, force_update: bool = False) -> bool:
        try:
            synced = self.sync_from_manifest()
            if synced is None:
                log.warning("No skin listing available - the skin library is left as it is")
                self._emit_progress(100, "Skin update unavailable")
                return False
            return synced
        except Exception as e:
            log.error(f"Failed to check for updates: {e}")
            self._emit_progress(100, f"Failed: {e}")
            return False
    
    def get_skin_stats(self) -> dict:
        if not self.target_dir.exists():
            return {}
        
        stats = {}
        for champion_dir in self.target_dir.iterdir():
            if champion_dir.is_dir():
                skin_files = list(champion_dir.glob("*.zip")) + list(champion_dir.glob("*.fantome"))
                stats[champion_dir.name] = len(skin_files)

        return stats
    
    def get_detailed_stats(self) -> Dict[str, int]:
        if not self.target_dir.exists():
            return {'total_skins': 0, 'total_chromas': 0, 'total_ids': 0, 'total_previews': 0}
        
        total_skins = 0
        total_chromas = 0
        total_previews = 0
        
        for champion_dir in self.target_dir.iterdir():
            if not champion_dir.is_dir():
                continue
            
            for skin_dir in champion_dir.iterdir():
                if not skin_dir.is_dir():
                    continue
                
                try:
                    int(skin_dir.name)
                    
                    skin_zip = skin_dir / f"{skin_dir.name}.zip"
                    skin_fantome = skin_dir / f"{skin_dir.name}.fantome"
                    skin_png = skin_dir / f"{skin_dir.name}.png"

                    if skin_zip.exists() or skin_fantome.exists():
                        total_skins += 1
                    if skin_png.exists():
                        total_previews += 1

                    for chroma_dir in skin_dir.iterdir():
                        if chroma_dir.is_dir():
                            try:
                                int(chroma_dir.name)

                                chroma_zip = chroma_dir / f"{chroma_dir.name}.zip"
                                chroma_fantome = chroma_dir / f"{chroma_dir.name}.fantome"
                                chroma_png = chroma_dir / f"{chroma_dir.name}.png"

                                if chroma_zip.exists() or chroma_fantome.exists():
                                    total_chromas += 1
                                if chroma_png.exists():
                                    total_previews += 1
                            except ValueError:
                                continue
                except ValueError:
                    continue
        
        return {
            'total_skins': total_skins,
            'total_chromas': total_chromas,
            'total_ids': total_skins + total_chromas,
            'total_previews': total_previews
        }


def download_skins_from_repo(
    target_dir: Path = None,
    force_update: bool = False,
    tray_manager=None,
    use_incremental: bool = True,
    progress_callback: Optional[ProgressCallback] = None,
) -> bool:
    try:
        downloader = RepoDownloader(target_dir, progress_callback=progress_callback)

        success = downloader.download_incremental_updates(force_update)

        if success:
            log.info("Skin library sync complete (skins + previews)")

        return success
        
    except Exception as e:
        log.error(f"Repository download failed: {e}")
        return False
