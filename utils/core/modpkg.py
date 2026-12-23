from __future__ import annotations

import json
import mmap
import os
import re
import struct
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Iterator, NamedTuple, Optional, Union

import xxhash
import zstandard

from utils.core.logging import get_logger

log = get_logger()

MODPKG_SUFFIX = ".modpkg"

_MAGIC = b"_modpkg_"
_FORMAT_VERSION = 1
_NONE = 0xFFFFFFFF
_BASE_LAYER = b"base"
_METADATA_PATHS = (b"_meta_/info.msgpack", b"_meta_/metadata.msgpack")
_THUMBNAIL_PATH = b"_meta_/thumbnail.webp"

_U32 = struct.Struct("<I")
_I32 = struct.Struct("<i")
_HEADER = struct.Struct("<III")
_RECORD = struct.Struct("<QQBQQQQIII")

_RAW = 0
_ZSTD = 1
_MAX_CHUNK_SIZE = 512 * 1024 * 1024
_DECOMPRESS_STEP = 16 * 1024 * 1024

_WAD_FOLDER = re.compile(r"[a-z0-9_.-]+\.wad(\.client)?")
_EXTENSION = re.compile(r"\.[a-z0-9_-]{1,16}")
_HEX_NAME = re.compile(r"[0-9a-fA-F]{16}")


class ModpkgError(ValueError):
    pass


class _Record(NamedTuple):
    path_hash: int
    data_offset: int
    compression: int
    compressed_size: int
    uncompressed_size: int
    compressed_checksum: int
    uncompressed_checksum: int
    path_index: int
    layer_index: int
    wad_index: int


class ModPackage:
    def __init__(self, data) -> None:
        self._data = data
        cursor = _Cursor(data)
        if cursor.take(len(_MAGIC)) != _MAGIC:
            raise ModpkgError("Not a .modpkg mod package")
        version, signature_size, chunk_count = cursor.unpack(_HEADER)
        if version != _FORMAT_VERSION:
            raise ModpkgError(f"Unsupported .modpkg format version {version}")
        cursor.take(signature_size)

        self.layers = [(cursor.counted_name(), cursor.unpack(_I32)[0]) for _ in cursor.count(8)]
        self.paths = [cursor.terminated_name() for _ in cursor.count(1)]
        self.wads = [cursor.terminated_name() for _ in cursor.count(1)]
        base_layer = next(
            (index for index, (name, _) in enumerate(self.layers) if _canonical(name) == _BASE_LAYER),
            None,
        )
        if base_layer is None:
            raise ModpkgError("The .modpkg has no base layer")

        cursor.take(-cursor.offset % 8)
        if chunk_count > cursor.remaining // _RECORD.size:
            raise ModpkgError("The .modpkg file is truncated")
        self.records: list[_Record] = []
        contents: dict[tuple[int, int], tuple[int, int]] = {}
        for index in range(chunk_count):
            record = _Record._make(_RECORD.unpack_from(data, cursor.offset + index * _RECORD.size))
            self._check_record(record)
            content = (record.uncompressed_checksum, record.uncompressed_size)
            if contents.setdefault((record.path_hash, record.layer_index), content) != content:
                raise ModpkgError(f"The .modpkg holds two different files for {self.paths[record.path_index]}")
            self.records.append(record)

        self._wad_files: dict[str, _Record] = {}
        optional_layers = set()
        self.unplaced_file_count = 0
        placed = set()
        for record in self.records:
            if record.layer_index == _NONE:
                continue
            if record.layer_index != base_layer:
                optional_layers.add(self.layers[record.layer_index][0])
                continue
            stored_path = self.paths[record.path_index]
            if record.wad_index != _NONE:
                folder, path_hash = self.wads[record.wad_index].lower(), record.path_hash
            else:
                folder, path_hash = _legacy_wad_path(stored_path)
            if folder is None or not _WAD_FOLDER.fullmatch(folder):
                self.unplaced_file_count += 1
                continue
            if (folder, path_hash) in placed:
                continue
            placed.add((folder, path_hash))
            self._wad_files[f"WAD/{folder}/{path_hash:016x}{_extension(stored_path)}"] = record
        self.optional_layers = sorted(optional_layers)
        self._cached_layout: Optional[dict[str, Union[bytes, _Record]]] = None

    @classmethod
    @contextmanager
    def open(cls, path: Union[str, Path]) -> Iterator["ModPackage"]:
        with open(path, "rb") as stream:
            if os.fstat(stream.fileno()).st_size == 0:
                raise ModpkgError("Not a .modpkg mod package")
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                yield cls(data)

    @property
    def wad_file_count(self) -> int:
        return len(self._wad_files)

    def _check_record(self, record: _Record) -> None:
        if (
            record.compression not in (_RAW, _ZSTD)
            or record.path_index >= len(self.paths)
            or (record.layer_index != _NONE and record.layer_index >= len(self.layers))
            or (record.wad_index != _NONE and record.wad_index >= len(self.wads))
            or record.data_offset + record.compressed_size > len(self._data)
        ):
            raise ModpkgError("The .modpkg is damaged or was packed by an early LeagueToolkit version")

    def read(self, record: _Record) -> bytes:
        name = self.paths[record.path_index]
        if record.uncompressed_size > _MAX_CHUNK_SIZE:
            raise ModpkgError(f"File too large in the .modpkg: {name}")
        stored = self._data[record.data_offset:record.data_offset + record.compressed_size]
        content = _decompress(stored, record.uncompressed_size) if record.compression == _ZSTD else stored
        if (
            content is None
            or len(content) != record.uncompressed_size
            or xxhash.xxh3_64_intdigest(content) != record.uncompressed_checksum
        ):
            raise ModpkgError(f"Corrupted file in the .modpkg: {name}")
        return content

    def _meta_file(self, path: bytes) -> Optional[_Record]:
        return next(
            (
                record for record in self.records
                if record.layer_index == _NONE
                and record.wad_index == _NONE
                and _canonical(self.paths[record.path_index]) == path
            ),
            None,
        )

    def metadata(self) -> dict:
        for path in _METADATA_PATHS:
            record = self._meta_file(path)
            if record is None:
                continue
            try:
                document = _unpack_msgpack(self.read(record))
            except ModpkgError as e:
                log.warning(f"[MODPKG] Ignoring the package metadata: {e}")
                return {}
            return document if isinstance(document, dict) else {}
        return {}

    def _info_json(self) -> bytes:
        metadata = self.metadata()
        authors = metadata.get("authors")
        author_names = [
            _text(author.get("name"))
            for author in (authors if isinstance(authors, list) else [])
            if isinstance(author, dict)
        ]
        info = {
            "Name": _text(metadata.get("display_name")) or _text(metadata.get("name")),
            "Author": ", ".join(name for name in author_names if name),
            "Version": _text(metadata.get("version")),
            "Description": _text(metadata.get("description")),
        }
        return json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8")

    def _layout(self) -> dict[str, Union[bytes, _Record]]:
        layout = self._cached_layout
        if layout is None:
            layout = {"META/info.json": self._info_json()}
            thumbnail = self._meta_file(_THUMBNAIL_PATH)
            if thumbnail is not None:
                layout["META/image.webp"] = thumbnail
            layout.update(self._wad_files)
            self._cached_layout = layout
        return layout

    def file_paths(self) -> list[str]:
        return sorted(self._layout())

    def read_file(self, relative_path: str) -> bytes:
        source = self._layout()[relative_path]
        return source if isinstance(source, bytes) else self.read(source)

    def file_size(self, relative_path: str) -> int:
        source = self._layout()[relative_path]
        return len(source) if isinstance(source, bytes) else source.uncompressed_size

    def layer_files(self) -> Iterator[tuple[str, int, str, int, "_Record"]]:
        for record in self.records:
            if record.layer_index == _NONE:
                continue
            name, priority = self.layers[record.layer_index]
            if record.wad_index != _NONE:
                folder, path_hash = self.wads[record.wad_index].lower(), record.path_hash
            else:
                folder, path_hash = _legacy_wad_path(self.paths[record.path_index])
            if folder is None or not _WAD_FOLDER.fullmatch(folder):
                continue
            if not folder.endswith(".client"):
                folder += ".client"
            yield name, priority, folder, path_hash, record

    def layer_game_data(self) -> dict:
        out = {}
        for layer in self.metadata().get("layers") or []:
            if isinstance(layer, dict) and layer.get("name") and layer.get("game_data"):
                out[str(layer["name"])] = layer["game_data"]
        return out

    def iter_files(self) -> Iterator[tuple[str, bytes]]:
        for relative_path in self.file_paths():
            yield relative_path, self.read_file(relative_path)


def is_modpkg(path: Union[str, Path]) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(len(_MAGIC)) == _MAGIC
    except OSError:
        return False


def check_modpkg(path: Union[str, Path]) -> None:
    with ModPackage.open(path) as package:
        if not package.wad_file_count:
            raise ModpkgError("The .modpkg has no game files Dalia can inject")


def extract_modpkg(source: Union[str, Path], dest_dir: Union[str, Path]) -> None:
    source = Path(source)
    dest_dir = Path(dest_dir)
    with ModPackage.open(source) as package:
        if not package.wad_file_count:
            raise ModpkgError("The .modpkg has no game files Dalia can inject")
        if package.optional_layers:
            log.info(
                f"[MODPKG] {source.name}: skipping optional layers "
                f"{', '.join(package.optional_layers)} (Dalia injects the base layer)"
            )
        if package.unplaced_file_count:
            log.warning(f"[MODPKG] {source.name}: skipping {package.unplaced_file_count} files that target no game WAD")
        file_count = 0
        for relative_path, content in package.iter_files():
            target = dest_dir.joinpath(*relative_path.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            file_count += 1
    log.debug(f"[EXTRACT] Unpacked {file_count} files from {source.name} to {dest_dir}")


class _Cursor:
    def __init__(self, data) -> None:
        self.data = data
        self.offset = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.offset

    def take(self, size: int) -> bytes:
        if size > self.remaining:
            raise ModpkgError("The .modpkg file is truncated")
        value = self.data[self.offset:self.offset + size]
        self.offset += size
        return value

    def unpack(self, fmt: struct.Struct) -> tuple:
        return fmt.unpack(self.take(fmt.size))

    def count(self, min_entry_size: int) -> range:
        (count,) = self.unpack(_U32)
        if count * min_entry_size > self.remaining:
            raise ModpkgError("The .modpkg file is truncated")
        return range(count)

    def counted_name(self) -> str:
        (size,) = self.unpack(_U32)
        return _decode_name(self.take(size))

    def terminated_name(self) -> str:
        end = self.data.find(b"\x00", self.offset)
        if end < 0:
            raise ModpkgError("The .modpkg file is truncated")
        raw = self.take(end - self.offset)
        self.offset += 1
        return _decode_name(raw)


def _decode_name(raw: bytes) -> str:
    try:
        name = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ModpkgError("The .modpkg holds a name that is not valid UTF-8") from None
    if name.startswith(("/", "\\")) or ":" in name or ".." in re.split(r"[/\\]", name):
        raise ModpkgError(f"The .modpkg holds an unsafe path: {name}")
    return name


def _canonical(name: str) -> bytes:
    return name.encode("utf-8").lower()


def _legacy_wad_path(stored_path: str) -> tuple[Optional[str], int]:
    wad, _, inner_path = stored_path.replace("\\", "/").partition("/")
    if not inner_path:
        return None, 0
    stem = inner_path.split(".", 1)[0]
    if "/" not in inner_path and _HEX_NAME.fullmatch(stem):
        return wad.lower(), int(stem, 16)
    return wad.lower(), xxhash.xxh64_intdigest(inner_path.encode("utf-8").lower())


def _extension(stored_path: str) -> str:
    suffix = PurePosixPath(stored_path.replace("\\", "/")).suffix.lower()
    return suffix if _EXTENSION.fullmatch(suffix) else ""


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _decompress(stored: bytes, size: int) -> Optional[bytes]:
    parts = []
    total = 0
    try:
        with zstandard.ZstdDecompressor().stream_reader(stored) as reader:
            while total <= size:
                part = reader.read(min(size + 1 - total, _DECOMPRESS_STEP))
                if not part:
                    break
                parts.append(part)
                total += len(part)
    except zstandard.ZstdError:
        return None
    return b"".join(parts)


_MSGPACK_NUMBERS = {
    0xCA: struct.Struct(">f"),
    0xCB: struct.Struct(">d"),
    0xCC: struct.Struct(">B"),
    0xCD: struct.Struct(">H"),
    0xCE: struct.Struct(">I"),
    0xCF: struct.Struct(">Q"),
    0xD0: struct.Struct(">b"),
    0xD1: struct.Struct(">h"),
    0xD2: struct.Struct(">i"),
    0xD3: struct.Struct(">q"),
}
_MSGPACK_SIZED = {
    0xC4: ("bin", struct.Struct(">B")),
    0xC5: ("bin", struct.Struct(">H")),
    0xC6: ("bin", struct.Struct(">I")),
    0xC7: ("ext", struct.Struct(">B")),
    0xC8: ("ext", struct.Struct(">H")),
    0xC9: ("ext", struct.Struct(">I")),
    0xD9: ("str", struct.Struct(">B")),
    0xDA: ("str", struct.Struct(">H")),
    0xDB: ("str", struct.Struct(">I")),
    0xDC: ("array", struct.Struct(">H")),
    0xDD: ("array", struct.Struct(">I")),
    0xDE: ("map", struct.Struct(">H")),
    0xDF: ("map", struct.Struct(">I")),
}
_MSGPACK_FIXEXT_SIZES = {0xD4: 1, 0xD5: 2, 0xD6: 4, 0xD7: 8, 0xD8: 16}
_MSGPACK_CONSTANTS = {0xC0: None, 0xC2: False, 0xC3: True}
_MSGPACK_MAX_DEPTH = 32


def _unpack_msgpack(data: bytes) -> object:
    try:
        value, _ = _msgpack_value(data, 0, 0)
    except (IndexError, struct.error, TypeError, UnicodeDecodeError):
        raise ModpkgError("Unreadable .modpkg metadata") from None
    return value


def _msgpack_value(data: bytes, offset: int, depth: int) -> tuple[object, int]:
    if depth > _MSGPACK_MAX_DEPTH:
        raise ModpkgError("The .modpkg metadata is nested too deeply")
    head = data[offset]
    offset += 1
    if head <= 0x7F:
        return head, offset
    if head >= 0xE0:
        return head - 0x100, offset
    if head <= 0x8F:
        return _msgpack_map(data, offset, head & 0x0F, depth)
    if head <= 0x9F:
        return _msgpack_array(data, offset, head & 0x0F, depth)
    if head <= 0xBF:
        return _msgpack_bytes(data, offset, head & 0x1F, text=True)
    if head in _MSGPACK_CONSTANTS:
        return _MSGPACK_CONSTANTS[head], offset
    if head in _MSGPACK_NUMBERS:
        number = _MSGPACK_NUMBERS[head]
        return number.unpack_from(data, offset)[0], offset + number.size
    if head in _MSGPACK_FIXEXT_SIZES:
        return _msgpack_skip(data, offset, 1 + _MSGPACK_FIXEXT_SIZES[head])
    if head not in _MSGPACK_SIZED:
        raise ModpkgError(f"Unreadable .modpkg metadata (byte 0x{head:02x})")
    kind, length_field = _MSGPACK_SIZED[head]
    (length,) = length_field.unpack_from(data, offset)
    offset += length_field.size
    if kind == "str":
        return _msgpack_bytes(data, offset, length, text=True)
    if kind == "bin":
        return _msgpack_bytes(data, offset, length, text=False)
    if kind == "ext":
        return _msgpack_skip(data, offset, 1 + length)
    if kind == "array":
        return _msgpack_array(data, offset, length, depth)
    return _msgpack_map(data, offset, length, depth)


def _msgpack_bytes(data: bytes, offset: int, length: int, text: bool) -> tuple[object, int]:
    end = offset + length
    if end > len(data):
        raise ModpkgError("Truncated .modpkg metadata")
    raw = bytes(data[offset:end])
    return (raw.decode("utf-8") if text else raw), end


def _msgpack_skip(data: bytes, offset: int, length: int) -> tuple[None, int]:
    if offset + length > len(data):
        raise ModpkgError("Truncated .modpkg metadata")
    return None, offset + length


def _msgpack_array(data: bytes, offset: int, count: int, depth: int) -> tuple[list, int]:
    if count > len(data) - offset:
        raise ModpkgError("Truncated .modpkg metadata")
    items = []
    for _ in range(count):
        item, offset = _msgpack_value(data, offset, depth + 1)
        items.append(item)
    return items, offset


def _msgpack_map(data: bytes, offset: int, count: int, depth: int) -> tuple[dict, int]:
    if count * 2 > len(data) - offset:
        raise ModpkgError("Truncated .modpkg metadata")
    result = {}
    for _ in range(count):
        key, offset = _msgpack_value(data, offset, depth + 1)
        value, offset = _msgpack_value(data, offset, depth + 1)
        result[key] = value
    return result, offset
