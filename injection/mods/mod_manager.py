from pathlib import Path

from utils.core.logging import get_logger, log_success
from utils.core.junction import link_file, safe_remove_entry

log = get_logger()


class ModManager:
    def __init__(self, mods_dir: Path):
        self.mods_dir = mods_dir
        self.mods_dir.mkdir(parents=True, exist_ok=True)

    def clean_mods_dir(self):
        if not self.mods_dir.exists():
            self.mods_dir.mkdir(parents=True, exist_ok=True)
            return
        for p in self.mods_dir.iterdir():
            safe_remove_entry(p)

    def link_archive(self, zp: Path) -> Path:
        target = self.mods_dir / zp.stem
        safe_remove_entry(target)
        link_file(zp, target)
        log_success(log, f"Linked skin archive: {zp.name}", "ðŸ“¦")
        return target
