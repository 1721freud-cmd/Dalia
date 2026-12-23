import io
import os
import zipfile
from pathlib import Path
from typing import List, Optional, Union

from utils.core.logging import get_logger
from utils.core.modpkg import MODPKG_SUFFIX, extract_modpkg

log = get_logger()

MOD_ARCHIVE_SUFFIXES = (".zip", ".fantome", MODPKG_SUFFIX)


MAX_ARCHIVE_ENTRIES = 200_000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 16 * 1024 ** 3


class UnsafePathError(Exception):
    pass


class ArchiveTooLargeError(UnsafePathError):
    pass


def _validate_members(zf: zipfile.ZipFile, dest_resolved: Path) -> None:
    members = zf.infolist()
    if len(members) > MAX_ARCHIVE_ENTRIES:
        log.error(f"[SECURITY] Blocked archive with {len(members)} entries")
        raise ArchiveTooLargeError(f"archive has {len(members)} entries (limit {MAX_ARCHIVE_ENTRIES})")
    total = sum(member.file_size for member in members)
    if total > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
        log.error(f"[SECURITY] Blocked archive that unpacks to {total} bytes")
        raise ArchiveTooLargeError(
            f"archive unpacks to {total / 1024 ** 3:.1f} GiB (limit {MAX_ARCHIVE_UNCOMPRESSED_BYTES / 1024 ** 3:.0f} GiB)"
        )
    for member in members:
        target_path = dest_resolved / member.filename
        if not is_safe_path(dest_resolved, target_path):
            log.error(f"[SECURITY] Blocked unsafe path in archive: {member.filename}")
            raise UnsafePathError(
                f"Attempted path traversal detected: '{member.filename}' would extract outside target directory"
            )


def join_within(resolved_base: Path, relative_path: str) -> Optional[Path]:
    candidate = Path(os.path.normpath(resolved_base / relative_path))
    return candidate if candidate.is_relative_to(resolved_base) else None


def is_safe_path(base_dir: Path, target_path: Path) -> bool:
    try:
        base_resolved = base_dir.resolve()
        target_resolved = target_path.resolve()

        return target_resolved.is_relative_to(base_resolved)
    except (OSError, ValueError):
        return False


def safe_extractall(zip_path: Union[str, Path], dest_dir: Union[str, Path]) -> None:
    zip_path = Path(zip_path)
    dest_dir = Path(dest_dir)

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    with zipfile.ZipFile(zip_path, 'r') as zf:
        _validate_members(zf, dest_resolved)
        zf.extractall(dest_dir)
        log.debug(f"[EXTRACT] Safely extracted {len(zf.namelist())} files to {dest_dir}")


def safe_extractall_from_bytes(data: bytes, dest_dir: Union[str, Path]) -> None:
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    with zipfile.ZipFile(io.BytesIO(data), 'r') as zf:
        _validate_members(zf, dest_resolved)
        zf.extractall(dest_dir)
        log.debug(f"[EXTRACT] Safely extracted {len(zf.namelist())} files from memory to {dest_dir}")


def safe_extract(zip_path: Union[str, Path], member: str, dest_dir: Union[str, Path]) -> Path:
    zip_path = Path(zip_path)
    dest_dir = Path(dest_dir)

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    target_path = dest_resolved / member

    if not is_safe_path(dest_resolved, target_path):
        log.error(f"[SECURITY] Blocked unsafe path extraction: {member}")
        raise UnsafePathError(
            f"Attempted path traversal detected: '{member}' would extract outside target directory"
        )

    with zipfile.ZipFile(zip_path, 'r') as zf:
        zf.extract(member, dest_dir)
        log.debug(f"[EXTRACT] Safely extracted {member} to {dest_dir}")

    return target_path


def check_mod_archive(zip_path: Union[str, Path]) -> List[str]:
    zip_path = Path(zip_path)
    with zipfile.ZipFile(zip_path, 'r') as zf:
        _validate_members(zf, (zip_path.parent / zip_path.stem).resolve())
        return [info.filename for info in zf.infolist() if not info.is_dir()]


def extract_mod_archive(archive_path: Union[str, Path], dest_dir: Union[str, Path]) -> None:
    if Path(archive_path).suffix.lower() == MODPKG_SUFFIX:
        extract_modpkg(archive_path, dest_dir)
    else:
        safe_extractall(archive_path, dest_dir)
