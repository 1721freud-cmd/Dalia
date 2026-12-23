from __future__ import annotations

import time
from typing import Callable, Dict, Optional

from utils.core.junction import safe_remove_entry
from utils.core.logging import get_logger
from utils.core.paths import get_injection_dir

from .storage import ModStorageService

log = get_logger()

EXTRACT_CACHE = ".extract_cache"
EXTRACT_CACHE_CLEARED = ".archives-linked"


def convert_folder_mods(
    storage: Optional[ModStorageService] = None,
    progress: Optional[Callable[[int, int, str], None]] = None,
) -> int:
    storage = storage or ModStorageService()
    folders = storage.folder_mods()
    renamed: Dict[str, str] = {}
    if folders:
        log.info(f"[MODS] Packing {len(folders)} mod(s) stored as folders into archives")
    for index, folder in enumerate(folders, 1):
        if progress is not None:
            progress(index, len(folders), folder.name)
        started = time.monotonic()
        try:
            archive = storage.convert_folder_mod(folder)
        except Exception as e:
            log.warning(f"[MODS] Could not pack {folder.name} into an archive ({e}): it stays a folder for now")
            continue
        if archive is None:
            continue
        renamed[folder.relative_to(storage.mods_root).as_posix()] = archive.relative_to(storage.mods_root).as_posix()
        log.info(
            f"[MODS] Packed {folder.name} into {archive.name} ({archive.stat().st_size / 1024 ** 2:.0f} MB) "
            f"in {time.monotonic() - started:.1f}s"
        )
    if renamed:
        rename_saved_paths(renamed)
    _clear_extract_cache()
    return len(renamed)


def rename_saved_paths(renamed: Dict[str, str]) -> bool:
    from utils.core import historic, mod_historic

    updated = True
    for module in (historic, mod_historic):
        try:
            changed = module.rename_mod_paths(renamed)
        except Exception as e:
            log.warning(f"[MODS] Could not update the saved mods in {module.__name__}: {e}")
            updated = False
            continue
        if changed:
            log.info(f"[MODS] Pointed {changed} saved selection(s) at the mods' new paths")
    return updated


def _clear_extract_cache() -> None:
    cache = get_injection_dir() / EXTRACT_CACHE
    marker = cache / EXTRACT_CACHE_CLEARED
    if not cache.is_dir() or marker.exists():
        return
    try:
        for entry in cache.iterdir():
            safe_remove_entry(entry)
        marker.write_text("Mod archives are linked, not extracted\n", encoding="utf-8")
        log.info("[MODS] Removed the extracted copies of mod archives (they are linked now)")
    except OSError as e:
        log.debug(f"[MODS] Could not clear {cache}: {e}")
