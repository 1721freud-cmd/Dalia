from __future__ import annotations

import io
import zipfile
from contextlib import ExitStack
from pathlib import Path
from typing import BinaryIO, Dict, List, Optional

from utils.core.modpkg import ModPackage, is_modpkg

_ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06")


def is_mod_archive(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(4) in _ZIP_SIGNATURES
    except OSError:
        return False


def _key(relative: str) -> str:
    return str(relative).replace("\\", "/").strip("/").casefold()


def _prefix(folder: str) -> str:
    key = _key(folder)
    return f"{key}/" if key else ""


def _stored_path(name: str) -> str:
    return name.replace("\\", "/").lstrip("/")


class ModFiles:
    def __init__(self, mod: Path) -> None:
        self.mod = Path(mod)
        self._archive: Optional[zipfile.ZipFile] = None
        self._package: Optional[ModPackage] = None
        self._mounted = ExitStack()
        self._entries: Dict[str, str] = {}
        if self.mod.is_file() and is_modpkg(self.mod):
            try:
                self._package = self._mounted.enter_context(ModPackage.open(self.mod))
                for name in self._package.file_paths():
                    self._entries.setdefault(_key(name), name)
            except BaseException:
                self._mounted.close()
                raise
        elif self.mod.is_file():
            self._archive = zipfile.ZipFile(self.mod)
            for info in self._archive.infolist():
                if not info.is_dir():
                    self._entries.setdefault(_key(info.filename), info.filename)

    def __enter__(self) -> "ModFiles":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self._archive is not None:
            self._archive.close()
        self._mounted.close()

    @property
    def is_archive(self) -> bool:
        return self._archive is not None or self._package is not None

    def is_file(self, relative: str) -> bool:
        if not self.is_archive:
            return (self.mod / relative).is_file()
        return _key(relative) in self._entries

    def is_dir(self, relative: str) -> bool:
        if not self.is_archive:
            return (self.mod / relative).is_dir()
        prefix = _prefix(relative)
        return any(key.startswith(prefix) for key in self._entries)

    def children(self, relative: str = "") -> List[str]:
        if not self.is_archive:
            try:
                return [path.name for path in (self.mod / relative).iterdir()]
            except OSError:
                return []
        prefix = _prefix(relative)
        names: Dict[str, str] = {}
        for key, name in self._entries.items():
            if key.startswith(prefix):
                child = _stored_path(name)[len(prefix):].split("/", 1)[0]
                names.setdefault(child.casefold(), child)
        return list(names.values())

    def files_under(self, relative: str = "") -> List[str]:
        if not self.is_archive:
            folder = self.mod / relative
            try:
                return [path.relative_to(self.mod).as_posix() for path in folder.rglob("*") if path.is_file()]
            except OSError:
                return []
        prefix = _prefix(relative)
        return [_stored_path(name) for key, name in self._entries.items() if key.startswith(prefix)]

    def open(self, relative: str) -> BinaryIO:
        if not self.is_archive:
            return open(self.mod / relative, "rb")
        name = self._entries.get(_key(relative))
        if name is None:
            raise FileNotFoundError(f"{relative} is not in {self.mod.name}")
        if self._package is not None:
            return io.BytesIO(self._package.read_file(name))
        return self._archive.open(name)

    def read(self, relative: str) -> bytes:
        with self.open(relative) as stream:
            return stream.read()

    def member(self, relative: str) -> Optional[zipfile.ZipInfo]:
        if self._archive is None:
            return None
        name = self._entries.get(_key(relative))
        return self._archive.getinfo(name) if name is not None else None

    def size(self, relative: str) -> int:
        if self._package is not None:
            name = self._entries.get(_key(relative))
            if name is None:
                raise FileNotFoundError(f"{relative} is not in {self.mod.name}")
            return self._package.file_size(name)
        info = self.member(relative)
        if info is not None:
            return info.file_size
        if self._archive is not None:
            raise FileNotFoundError(f"{relative} is not in {self.mod.name}")
        return (self.mod / relative).stat().st_size

    def span(self, relative: str) -> Optional[tuple]:
        if self._package is not None:
            if _key(relative) not in self._entries:
                raise FileNotFoundError(f"{relative} is not in {self.mod.name}")
            return None
        if self._archive is None:
            path = self.mod / relative
            return path, 0, path.stat().st_size
        info = self.member(relative)
        if info is None:
            raise FileNotFoundError(f"{relative} is not in {self.mod.name}")
        if info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 0x1:
            return None
        with open(self.mod, "rb") as handle:
            handle.seek(info.header_offset)
            header = handle.read(30)
        if len(header) != 30 or header[:4] != b"PK\x03\x04":
            raise zipfile.BadZipFile(f"{relative}: bad local file header in {self.mod.name}")
        name_length, extra_length = int.from_bytes(header[26:28], "little"), int.from_bytes(header[28:30], "little")
        return self.mod, info.header_offset + 30 + name_length + extra_length, info.file_size
