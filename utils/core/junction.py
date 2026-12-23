import os
import shutil
import stat
from pathlib import Path
from typing import Union

from utils.core.logging import get_logger
from utils.core.safe_extract import MOD_ARCHIVE_SUFFIXES

log = get_logger()


def is_junction(path: Union[str, Path]) -> bool:
    path = Path(path)
    try:
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except (OSError, ValueError, AttributeError):
        return False


def create_junction(source: Path, link: Path) -> bool:
    source = Path(source).resolve()
    link = Path(link)

    try:
        import _winapi
        _winapi.CreateJunction(str(source), str(link))
        log.info(f"[JUNCTION] Created junction: {link} -> {source}")
        return True
    except Exception as exc:
        log.warning(f"[JUNCTION] CreateJunction failed ({exc}), falling back to copytree")
        try:
            shutil.copytree(source, link, dirs_exist_ok=True)
            log.info(f"[JUNCTION] Fallback copytree: {source} -> {link}")
        except Exception as copy_exc:
            log.error(f"[JUNCTION] Fallback copytree also failed: {copy_exc}")
        return False


def link_file(source: Path, link: Path) -> bool:
    source, link = Path(source), Path(link)
    try:
        os.link(source, link)
        return True
    except OSError as exc:
        log.debug(f"[JUNCTION] Could not hard link {source.name} ({exc}), copying it")
    shutil.copyfile(source, link)
    return False


def safe_remove_entry(path: Union[str, Path]) -> None:
    path = Path(path)

    if is_junction(path):
        try:
            os.rmdir(path)
            log.debug(f"[JUNCTION] Removed junction: {path}")
        except OSError as exc:
            log.warning(f"[JUNCTION] Failed to remove junction {path}: {exc}")
        return

    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
        return

    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass


def link_or_extract(source: Path, dest: Path) -> None:
    source = Path(source)
    dest = Path(dest)

    if source.is_dir():
        create_junction(source, dest)

    elif source.is_file() and source.suffix.lower() in MOD_ARCHIVE_SUFFIXES:
        link_file(source, dest)

    elif source.is_file():
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest / source.name)
        log.info(f"[JUNCTION] Copied file: {source.name} -> {dest}")

    else:
        log.warning(f"[JUNCTION] Source does not exist: {source}")
