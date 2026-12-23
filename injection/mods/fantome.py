from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Optional

from utils.core.logging import get_logger

from .mod_files import ModFiles

log = get_logger()

_INFO_PATH = Path("META") / "info.json"
_METADATA_PATH = Path("metadata.json")
_COMPRESSION = zipfile.ZIP_DEFLATED
_COMPRESS_LEVEL = 1
_PACKED_WAD = re.compile(r"^(?:WAD|WAD_[A-Za-z0-9_-]+)/[^/]+\.wad(?:\.client|\.mobile)?$", re.IGNORECASE)


def is_packed_wad(relative: str) -> bool:
    return bool(_PACKED_WAD.match(relative.replace("\\", "/")))


def _compression_for(relative: str) -> int:
    return zipfile.ZIP_STORED if _PACKED_WAD.match(relative) else _COMPRESSION


def read_info(mod: Path) -> dict:
    try:
        with ModFiles(mod) as files:
            document = json.loads(files.read(_INFO_PATH.as_posix()).decode("utf-8-sig"))
        return document if isinstance(document, dict) else {}
    except (OSError, ValueError, zipfile.BadZipFile):
        return {}


def fantome_metadata(mod_folder: Path, name: Optional[str] = None) -> dict:
    existing = mod_folder / _METADATA_PATH
    try:
        document = json.loads(existing.read_text(encoding="utf-8"))
        if isinstance(document, dict) and document.get("name"):
            return document
    except (OSError, ValueError):
        pass

    info = read_info(mod_folder)
    name = str(info.get("Name") or "").strip() or name or mod_folder.name
    metadata = {"name": name}
    author = str(info.get("Author") or "").strip()
    if author:
        metadata["author"] = author
    version = str(info.get("Version") or "").strip()
    if version:
        metadata["version"] = version
    description = str(info.get("Description") or "").strip()
    if description:
        metadata["description"] = description
    return metadata


def write_fantome_zip(mod_folder: Path, dest: Path, metadata: bool = True, name: Optional[str] = None) -> Path:
    if not mod_folder.is_dir():
        raise FileNotFoundError(f"mod folder not found: {mod_folder}")

    with zipfile.ZipFile(dest, "w", _COMPRESSION, compresslevel=_COMPRESS_LEVEL) as archive:
        for path in sorted(mod_folder.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(mod_folder).as_posix()
            if metadata and relative == _METADATA_PATH.as_posix():
                continue
            archive.write(path, relative, compress_type=_compression_for(relative))
        if metadata:
            archive.writestr(
                _METADATA_PATH.as_posix(),
                json.dumps(fantome_metadata(mod_folder, name), ensure_ascii=False, indent=2),
            )
    log.debug(f"[FANTOME] Packed {mod_folder.name} -> {dest.name}")
    return dest
