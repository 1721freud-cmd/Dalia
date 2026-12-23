from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Callable, Dict, Iterable, List, Literal, Mapping, Optional, Union, get_args

from utils.core.atomic_file import atomic_write
from utils.core.logging import get_logger
from utils.core.modpkg import MODPKG_SUFFIX
from utils.core.safe_extract import MOD_ARCHIVE_SUFFIXES

from .mod_facts import archive_index_hash, compute_mod_hashes
from .mod_source import ModSource, DaliaFile

log = get_logger()

MANIFEST_WRITERS_LOCK = threading.RLock()
_unreadable_manifests_logged: set[str] = set()

ModCategory = Literal["maps", "fonts", "announcers", "ui", "voiceover", "loading_screen", "vfx", "sfx", "others"]
ModKind = Union[Literal["skins"], ModCategory]
SKINS: ModKind = "skins"
MOD_CATEGORIES: tuple[ModCategory, ...] = get_args(ModCategory)
TARGET_METADATA = "rose_mod_targets.json"
LEGACY_TARGET_METADATA = "rose_wad_targets.json"
CATEGORY_METADATA = "rose_category_mods.json"
ARCHIVE_SUFFIX = ".fantome"
SOURCE_HASHES = "sourceHashes"
SOURCE_HASH = "sourceHash"
INDEX_HASH = "indexHash"
MAP_ID = "map"

_METADATA_NAMES = {TARGET_METADATA, LEGACY_TARGET_METADATA, CATEGORY_METADATA}

_LEGACY_ENTRY_FIELDS = ("ltkId", "missing", "ltkStamp")
_LEGACY_MANIFEST_FIELDS = ("pendingRemovals",)


class UnreadableManifest(ValueError):
    pass


@dataclass(frozen=True)
class SavedMod:
    kind: ModKind
    manifest_dir: Path
    key: str
    name: str
    identity: str
    dalia_copy: Optional[Path]
    display_name: Optional[str]
    target_skin_ids: tuple[int, ...]
    updated_at: float
    metadata: Mapping[str, object] = field(compare=False)

    @property
    def registered(self) -> bool:
        return bool(self.key)

    @property
    def available(self) -> bool:
        return self.dalia_copy is not None

    @property
    def own_folder(self) -> Optional[Path]:
        copy = self.dalia_copy
        return copy if copy is not None and copy.is_dir() else None

    def image_paths(self) -> tuple[Path, Path]:
        folder = self.own_folder
        if folder is not None:
            return folder / "META" / "image.png", folder / "META" / "image.webp"
        return self.sidecar(".png"), self.sidecar(".webp")

    @property
    def source(self) -> ModSource:
        return DaliaFile.at(self.dalia_copy or self.manifest_dir / PurePosixPath(self.identity).name)

    @property
    def storage_id(self) -> Optional[int]:
        return int(self.manifest_dir.name) if self.kind == SKINS else None

    def sidecar(self, suffix: str) -> Path:
        return self.manifest_dir / f"{self.name}{suffix}"

    def path(self, mods_root: Path) -> Path:
        return Path(mods_root) / self.identity


def read_manifest(manifest_path: Path) -> Optional[dict]:
    try:
        payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, TypeError, ValueError) as e:
        if str(manifest_path) not in _unreadable_manifests_logged:
            _unreadable_manifests_logged.add(str(manifest_path))
            log.warning(f"[MODS] Could not read mod manifest {manifest_path}: {e}")
        return None
    return payload if isinstance(payload, dict) else {}


def normalize_target_ids(value: object) -> tuple[int, ...]:
    if isinstance(value, dict):
        value = (
            value.get("targets")
            or value.get("skinIds")
            or value.get("targetSkinIds")
            or value.get("affectedSkinIds")
            or []
        )
    if isinstance(value, (str, bytes)) or value is None:
        return ()
    try:
        values = iter(value)
    except TypeError:
        return ()
    normalized = set()
    for raw_value in values:
        try:
            skin_id = int(raw_value)
        except (TypeError, ValueError):
            continue
        if skin_id > 0:
            normalized.add(skin_id)
    return tuple(sorted(normalized))


@dataclass(frozen=True)
class _Directory:
    kind: ModKind
    path: Path
    relative: PurePosixPath
    skins_folder_number: Optional[int] = None
    per_skin_legacy: bool = False

    @property
    def manifest(self) -> Path:
        return self.path / (TARGET_METADATA if self.kind == SKINS else CATEGORY_METADATA)


@dataclass
class _Entry:
    key: str
    name: str
    metadata: dict
    targets: tuple[int, ...]


def _skins_directory(path: Path) -> Optional[_Directory]:
    try:
        storage_id = int(path.name)
    except ValueError:
        return None
    if storage_id <= 0:
        return None
    return _Directory(SKINS, path, PurePosixPath(SKINS, path.name), storage_id, storage_id % 1000 != 0)


def _directories(mods_root: Path, kind: Optional[str] = None,
                 champion_id: Optional[int] = None) -> List[_Directory]:
    if kind is not None and kind != SKINS and kind not in MOD_CATEGORIES:
        return []
    directories: List[_Directory] = []
    if kind in (None, SKINS):
        try:
            children = list((mods_root / SKINS).iterdir())
        except OSError:
            children = []
        found = []
        for child in children:
            directory = _skins_directory(child)
            if directory is None:
                continue
            if champion_id is not None and directory.skins_folder_number // 1000 != champion_id:
                continue
            if child.is_dir():
                found.append(directory)
        directories.extend(sorted(found, key=lambda d: d.skins_folder_number))
    if kind is None:
        categories = MOD_CATEGORIES
    elif kind == SKINS:
        categories = ()
    else:
        categories = (kind,)
    for category in categories:
        path = mods_root / category
        if path.is_dir():
            directories.append(_Directory(category, path, PurePosixPath(category)))
    return directories


def _read_directory_manifest(directory: _Directory) -> Optional[dict]:
    payload = read_manifest(directory.manifest)
    if directory.kind != SKINS or payload:
        return payload
    legacy = read_manifest(directory.path / LEGACY_TARGET_METADATA)
    return legacy if legacy or payload is not None else None


def _writable_manifest(directory: _Directory) -> Optional[dict]:
    payload = read_manifest(directory.manifest)
    if payload is None or payload or directory.kind != SKINS:
        return payload
    return read_manifest(directory.path / LEGACY_TARGET_METADATA)


def _entry_name(directory: _Directory, key: str, metadata: Mapping) -> str:
    if directory.kind == SKINS:
        return str(metadata.get("name") or key)
    return _category_mod_name(metadata, key)


def _category_mod_name(metadata: Mapping, key: str) -> str:
    return str(metadata.get("path") or key).replace("\\", "/").strip("/")


def _entries(directory: _Directory, payload: Optional[dict]) -> List[_Entry]:
    raw = payload.get("mods") if isinstance(payload, dict) else None
    if not isinstance(raw, dict):
        return []
    entries = []
    for raw_key, value in raw.items():
        key = str(raw_key)
        metadata = dict(value) if isinstance(value, dict) else {}
        name = _entry_name(directory, key, metadata)
        targets = normalize_target_ids(value) if directory.kind == SKINS else ()
        if not name or name in {".", ".."} or "/" in name or "\\" in name:
            continue
        for legacy in _LEGACY_ENTRY_FIELDS:
            metadata.pop(legacy, None)
        entries.append(_Entry(key, name, metadata, targets))
    return _one_entry_per_name(entries)


def _one_entry_per_name(entries: List[_Entry]) -> List[_Entry]:
    chosen: dict[str, _Entry] = {}
    for entry in entries:
        chosen.setdefault(entry.name.casefold(), entry)
    return [entry for entry in entries if chosen[entry.name.casefold()] is entry]


def _stored_candidates(directory: Path) -> List[tuple[Path, bool]]:
    try:
        children = sorted(directory.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    candidates = []
    for child in children:
        if child.name.startswith(".") or child.name in _METADATA_NAMES:
            continue
        if child.is_dir():
            candidates.append((child, True))
        elif child.is_file() and child.suffix.lower() in MOD_ARCHIVE_SUFFIXES:
            candidates.append((child, False))
    return candidates


def _modpkg_match(candidate: Path, entries: List[_Entry]) -> Optional[_Entry]:
    if not any(SOURCE_HASH in entry.metadata for entry in entries):
        return None
    try:
        with candidate.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError as e:
        log.debug(f"[MODS] Could not read {candidate.name} to match it to its manifest entry: {e}")
        return None
    return next((entry for entry in entries if entry.metadata.get(SOURCE_HASH) == digest), None)


def _content_match(candidate: Path, entries: List[_Entry]) -> Optional[_Entry]:
    if candidate.is_file() and candidate.suffix.lower() == MODPKG_SUFFIX:
        return _modpkg_match(candidate, entries)
    try:
        index_hash = archive_index_hash(candidate)
    except (OSError, zipfile.BadZipFile) as e:
        log.debug(f"[MODS] Could not read {candidate.name}'s index to match it to its manifest entry: {e}")
        index_hash = None
    if index_hash is not None:
        match = next((entry for entry in entries if entry.metadata.get(INDEX_HASH) == index_hash), None)
        if match is not None:
            return match
    entries = [entry for entry in entries if INDEX_HASH not in entry.metadata]
    if not entries:
        return None
    try:
        full_hash, wad_hashes = compute_mod_hashes(candidate)
    except Exception as e:
        log.debug(f"[MODS] Could not hash {candidate.name} to match it to its manifest entry: {e}")
        return None
    for entry in entries:
        stored_wad_hashes = entry.metadata.get("wadHashes")
        if (
            entry.key == full_hash
            or entry.metadata.get("folderHash") == full_hash
            or (wad_hashes and isinstance(stored_wad_hashes, dict) and stored_wad_hashes == wad_hashes)
        ):
            return entry
    return None


def _mtime(path: Path) -> Optional[float]:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _identity(directory: _Directory, name: str, stored: Optional[Path], is_dir: bool) -> str:
    if stored is not None and (is_dir or stored.suffix.lower() != ARCHIVE_SUFFIX):
        return f"{directory.relative}/{stored.name}"
    return f"{directory.relative}/{name}{ARCHIVE_SUFFIX}"


def _display_name(metadata: Mapping) -> Optional[str]:
    raw = metadata.get("displayName")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _updated_at(metadata: Mapping) -> float:
    raw = metadata.get("updatedAt")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return 0.0


def _directory_mods(directory: _Directory, match_content: bool = True) -> List[SavedMod]:
    payload = _read_directory_manifest(directory) or {}
    entries = _entries(directory, payload)
    default_targets: tuple[int, ...] = ()
    if directory.kind == SKINS:
        default_targets = normalize_target_ids(payload.get("targets") or payload.get("skinIds"))
        if directory.per_skin_legacy and not default_targets:
            default_targets = (directory.skins_folder_number,)

    by_key = {entry.key.casefold(): entry for entry in entries}
    by_name = {entry.name.casefold(): entry for entry in entries}
    copy_by_key: Dict[str, tuple[Path, bool]] = {}
    unmatched: List[tuple[Path, bool]] = []
    for candidate, is_dir in _stored_candidates(directory.path):
        stem = (candidate.name if is_dir else candidate.stem).casefold()
        entry = by_key.get(stem) or by_name.get(stem)
        if entry is not None and entry.key not in copy_by_key:
            copy_by_key[entry.key] = (candidate, is_dir)
        else:
            unmatched.append((candidate, is_dir))

    if directory.kind == SKINS and unmatched and match_content:
        _match_renamed(unmatched, entries, copy_by_key)

    mods: List[SavedMod] = []
    for entry in entries:
        copy, is_dir = copy_by_key.get(entry.key, (None, False))
        if copy is None:
            continue
        name = copy.name if is_dir else copy.stem
        targets = ()
        if directory.kind == SKINS:
            targets = entry.targets or default_targets or (directory.skins_folder_number,)
        updated_at = _mtime(copy)
        mods.append(SavedMod(
            kind=directory.kind,
            manifest_dir=directory.path,
            key=entry.key,
            name=name,
            identity=_identity(directory, name, copy, is_dir),
            dalia_copy=copy,
            display_name=_display_name(entry.metadata),
            target_skin_ids=tuple(targets),
            updated_at=updated_at if updated_at is not None else _updated_at(entry.metadata),
            metadata=MappingProxyType(entry.metadata),
        ))
    mods.extend(_unregistered_mods(directory, unmatched, default_targets))
    return sorted(mods, key=lambda mod: mod.name.lower())


def _match_renamed(unmatched: List[tuple[Path, bool]], entries: List[_Entry],
                   copy_by_key: Dict[str, tuple[Path, bool]]) -> None:
    unclaimed = [entry for entry in entries if entry.key not in copy_by_key]
    for candidate, is_dir in list(unmatched):
        if not unclaimed:
            break
        entry = _content_match(candidate, unclaimed)
        if entry is not None:
            copy_by_key[entry.key] = (candidate, is_dir)
            unclaimed.remove(entry)
            unmatched.remove((candidate, is_dir))


def _unregistered_mods(directory: _Directory, unmatched: List[tuple[Path, bool]],
                       default_targets: tuple[int, ...]) -> List[SavedMod]:
    if directory.kind != SKINS or not default_targets:
        return []
    mods = []
    for candidate, is_dir in unmatched:
        name = candidate.name if is_dir else candidate.stem
        mods.append(SavedMod(
            kind=SKINS,
            manifest_dir=directory.path,
            key="",
            name=name,
            identity=_identity(directory, name, candidate, is_dir),
            dalia_copy=candidate,
            display_name=None,
            target_skin_ids=default_targets,
            updated_at=_mtime(candidate) or 0.0,
            metadata=MappingProxyType({}),
        ))
    return mods


def iter_saved_mods(mods_root: Path, kind: Optional[str] = None, *,
                    champion_id: Optional[int] = None) -> List[SavedMod]:
    mods: List[SavedMod] = []
    for directory in _directories(Path(mods_root), kind, champion_id):
        mods.extend(_directory_mods(directory))
    return mods


def _relative_identity(mods_root: Path, relative_path: object) -> Optional[str]:
    text = str(relative_path or "").strip()
    if not text:
        return None
    if Path(text).is_absolute():
        try:
            text = Path(text).relative_to(mods_root).as_posix()
        except ValueError:
            return None
    parts = text.replace("\\", "/").strip("/").split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return "/".join(parts)


def _directory_of(mods_root: Path, parts: List[str]) -> Optional[_Directory]:
    if len(parts) == 2 and parts[0].casefold() == SKINS:
        directory = _skins_directory(mods_root / SKINS / parts[1])
        return directory if directory is not None and directory.path.is_dir() else None
    if len(parts) == 1:
        category = next((c for c in MOD_CATEGORIES if c.casefold() == parts[0].casefold()), None)
        if category is not None and (mods_root / category).is_dir():
            return _Directory(category, mods_root / category, PurePosixPath(category))
    return None


def _find(mods_root: Path, relative_path: object,
          match_content: bool = True) -> Optional[tuple[_Directory, SavedMod]]:
    wanted = _relative_identity(mods_root, relative_path)
    if wanted is None:
        return None
    directory = _directory_of(mods_root, wanted.split("/")[:-1])
    if directory is None:
        return None
    folded = wanted.casefold()
    mods = _directory_mods(directory, match_content)
    for mod in mods:
        if mod.identity.casefold() == folded:
            return directory, mod
    for mod in mods:
        aliases = {f"{directory.relative}/{mod.name}", f"{directory.relative}/{mod.name}{ARCHIVE_SUFFIX}"}
        if mod.dalia_copy is not None:
            aliases.add(f"{directory.relative}/{mod.dalia_copy.name}")
        if folded in {alias.casefold() for alias in aliases}:
            return directory, mod
    return None


def find_saved_mod(mods_root: Path, relative_path: object, *, match_content: bool = True) -> Optional[SavedMod]:
    found = _find(Path(mods_root), relative_path, match_content)
    return found[1] if found else None


def stored_skin(mod_path: Path) -> Optional[SavedMod]:
    path = Path(mod_path)
    directory = _skins_directory(path.parent)
    if directory is None:
        return None
    return next((
        mod for mod in _directory_mods(directory, match_content=False)
        if mod.registered and mod.dalia_copy is not None and mod.dalia_copy.name.casefold() == path.name.casefold()
    ), None)


def _write_json(path: Path, payload: dict) -> None:
    with atomic_write(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2))


def _change_manifest(directory: _Directory, change: Callable[[dict, dict], bool]) -> bool:
    with MANIFEST_WRITERS_LOCK:
        payload = _writable_manifest(directory)
        if payload is None:
            raise UnreadableManifest("The list of mods in this folder could not be read, so it was left unchanged")
        payload = dict(payload)
        raw_mods = payload.get("mods")
        mods = dict(raw_mods) if isinstance(raw_mods, dict) else {}
        if not change(payload, mods):
            return False
        _write_manifest(directory, payload, mods)
        return True


def _named(directory: _Directory, mods: dict, name: str) -> List[str]:
    return [
        key for key, value in mods.items()
        if _entry_name(directory, key, value if isinstance(value, dict) else {}).casefold() == name.casefold()
    ]


def _drop_entries(mods: dict, keys: Iterable[str]) -> None:
    for key in list(keys):
        del mods[key]


def update_saved_mod(mods_root: Path, relative_path: object, **fields: object) -> bool:
    with MANIFEST_WRITERS_LOCK:
        found = _find(Path(mods_root), relative_path)
        if found is None:
            log.debug(f"[MODS] {relative_path} is not a saved mod: no manifest entry was changed")
            return False
        return _merge_into_entry(*found, fields)


def _merge_into_entry(directory: _Directory, mod: SavedMod, fields: Mapping[str, object]) -> bool:
    def merge(_payload: dict, mods: dict) -> bool:
        key = mod.key
        if key:
            if key not in mods:
                log.debug(f"[MODS] {mod.name}'s manifest entry changed meanwhile: left unchanged")
                return False
            current = mods[key]
            entry = dict(current) if isinstance(current, dict) else {
                "name": mod.name, "targets": list(normalize_target_ids(current)),
            }
        else:
            key = mod.name
            if any(str(existing).casefold() == key.casefold() for existing in mods):
                return False
            entry = {"name": mod.name, "targets": list(mod.target_skin_ids)}
        for name, value in fields.items():
            if value is None:
                entry.pop(name, None)
            else:
                entry[name] = value
        mods[key] = entry
        return True

    try:
        return _change_manifest(directory, merge)
    except UnreadableManifest:
        log.warning(f"[MODS] The manifest of {mod.name} could not be read, so it was left unchanged")
        return False


def _mod_directory(mod: SavedMod) -> _Directory:
    if mod.kind == SKINS:
        return _skins_directory(mod.manifest_dir)
    return _Directory(mod.kind, mod.manifest_dir, PurePosixPath(mod.kind))


def remove_saved_mod(mods_root: Path, mod: SavedMod) -> bool:
    if not mod.registered:
        return True
    directory = _mod_directory(mod)

    def drop(_payload: dict, mods: dict) -> bool:
        removed = set(_named(directory, mods, mod.name))
        if mod.key in mods:
            removed.add(mod.key)
        _drop_entries(mods, removed)
        return bool(removed)

    try:
        _change_manifest(directory, drop)
    except UnreadableManifest:
        log.warning(f"[MODS] The manifest of {mod.name} could not be read, so it was left unchanged")
        return False
    return True


def add_saved_mod(mods_root: Path, archive: Path, targets: Iterable[int] = (), *,
                  source_hash: Optional[str] = None, index_hash: Optional[str] = None,
                  map_id: Optional[int] = None) -> None:
    mods_root = Path(mods_root)
    identity = _relative_identity(mods_root, archive)
    directory = _directory_of(mods_root, identity.split("/")[:-1]) if identity else None
    if directory is None:
        raise ValueError(f"{archive} is not in a saved mods folder")
    name = Path(identity).stem
    entry: dict = {"name": name}
    updated_at = _mtime(mods_root / identity)
    if updated_at is not None:
        entry["updatedAt"] = updated_at
    if source_hash is not None:
        entry[SOURCE_HASH] = source_hash
    if index_hash is not None:
        entry[INDEX_HASH] = index_hash
    if directory.kind == SKINS:
        entry["targets"] = list(targets)
    else:
        entry["path"] = name
        if map_id is not None:
            entry[MAP_ID] = int(map_id)

    def register(_payload: dict, mods: dict) -> bool:
        _drop_entries(mods, _named(directory, mods, name))
        mods[name] = entry
        return True

    _change_manifest(directory, register)


def set_targets(directory: Path, targets: Iterable[int], name: Optional[str] = None) -> None:
    folder = _skins_directory(Path(directory))
    if folder is None:
        raise ValueError(f"{directory} is not a champion's mods folder")
    targets = list(targets)

    def retarget(payload: dict, mods: dict) -> bool:
        if name is None:
            payload["targets"] = targets
            return True
        key = next(iter(_named(folder, mods, name)), name)
        current = mods.get(key)
        mods[key] = {**(current if isinstance(current, dict) else {"name": name}), "targets": targets}
        return True

    _change_manifest(folder, retarget)


def _write_manifest(directory: _Directory, payload: dict, mods: dict) -> None:
    payload["version"] = 1
    for legacy in _LEGACY_MANIFEST_FIELDS:
        payload.pop(legacy, None)
    for key, value in list(mods.items()):
        if isinstance(value, dict) and any(legacy in value for legacy in _LEGACY_ENTRY_FIELDS):
            mods[key] = {k: v for k, v in value.items() if k not in _LEGACY_ENTRY_FIELDS}
    if directory.kind == SKINS:
        payload.setdefault("championId", directory.skins_folder_number // 1000)
        payload.setdefault("targets", [directory.skins_folder_number] if directory.per_skin_legacy else [])
    else:
        payload["category"] = directory.kind
    payload["mods"] = dict(sorted(mods.items()))
    _write_json(directory.manifest, payload)
