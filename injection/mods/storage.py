from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import shutil
import tempfile
import time
import uuid
import zipfile
from pathlib import Path
from typing import List, Mapping, NamedTuple, Optional

from utils.core.junction import is_junction, safe_remove_entry
from utils.core.atomic_file import atomic_write
from utils.core.logging import get_logger
from utils.core.modpkg import MODPKG_SUFFIX, check_modpkg
from utils.core.paths import get_user_data_dir
from utils.core.safe_extract import (
    MOD_ARCHIVE_SUFFIXES,
    check_mod_archive,
    extract_mod_archive,
)
from utils.core.utilities import get_champion_id_from_skin_id

from . import manifest as saved_manifest
from .fantome import write_fantome_zip
from .manifest import MANIFEST_WRITERS_LOCK
from .manifest import SavedMod, normalize_target_ids
from .mod_facts import archive_index_hash
from .mod_files import ModFiles
from .mod_source import ModSource

log = get_logger()

_INFO_KEY = "meta/info.json"
_PREVIEW_IMAGES = (("META/image.png", ".png"), ("META/image.webp", ".webp"))

def _folder_file_sizes(folder: Path) -> dict[str, int]:
    def fail(error: OSError) -> None:
        raise error

    sizes = {}
    for root, _dirs, names in os.walk(folder, onerror=fail):
        for name in names:
            path = Path(root) / name
            sizes[path.relative_to(folder).as_posix()] = path.stat().st_size
    return sizes


def _occupied(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _check_packed(archive: Path, expected: dict[str, int], added_metadata: bool) -> None:
    with zipfile.ZipFile(archive) as packed:
        held = {info.filename: info.file_size for info in packed.infolist() if not info.is_dir()}
    if added_metadata:
        held.pop("metadata.json", None)
        expected = {name: size for name, size in expected.items() if name != "metadata.json"}
    if held != expected:
        missing = sorted(set(expected) - set(held))[:3]
        raise OSError(f"the archive does not hold the folder's files as they are (missing: {missing or 'none'})")


def _remove_sidecar_file(sidecar: Path) -> None:
    if sidecar.is_file():
        safe_remove_entry(sidecar)


class AddedMod(NamedTuple):
    identity_path: Path
    name: str
    nothing_added: bool = False


@dataclass(frozen=True)
class SkinModEntry:
    champion_id: Optional[int]
    skin_id: int
    mod_name: str
    path: Path
    updated_at: float
    description: Optional[str] = None
    target_skin_ids: tuple[int, ...] = ()
    display_name: Optional[str] = None
    source: Optional[ModSource] = None
    image_files: tuple[Path, ...] = ()


class ModStorageService:
    CHAMPION_LIST_CACHE_SECONDS = 0.75
    MAX_WINDOWS_PATH_LENGTH = 259
    MAX_MOD_NAME_LENGTH = 120
    IMPORT_TEMP_PREFIX = ".rose-import-"
    CONVERT_TEMP_PREFIX = ".rose-convert-"
    ARCHIVE_SUFFIX = saved_manifest.ARCHIVE_SUFFIX
    IMAGE_SIDECAR_SUFFIXES = (".png", ".webp")
    DESCRIPTION_SIDECAR_SUFFIX = ".txt"
    MAX_MOD_IMAGE_BYTES = 5 * 1024 * 1024
    TARGET_METADATA = saved_manifest.TARGET_METADATA
    LEGACY_TARGET_METADATA = saved_manifest.LEGACY_TARGET_METADATA
    CATEGORY_METADATA = saved_manifest.CATEGORY_METADATA

    CATEGORY_SKINS = saved_manifest.SKINS
    MOD_CATEGORIES = saved_manifest.MOD_CATEGORIES
    (
        CATEGORY_MAPS,
        CATEGORY_FONTS,
        CATEGORY_ANNOUNCERS,
        CATEGORY_UI,
        CATEGORY_VOICEOVER,
        CATEGORY_LOADING_SCREEN,
        CATEGORY_VFX,
        CATEGORY_SFX,
        CATEGORY_OTHERS,
    ) = MOD_CATEGORIES
    ROOT_CATEGORIES = (CATEGORY_SKINS, *MOD_CATEGORIES)

    def __init__(self, mods_root: Optional[Path] = None):
        self.mods_root = mods_root or (get_user_data_dir() / "mods")
        self._storage_lock = MANIFEST_WRITERS_LOCK
        self._champion_listing_cache: dict[
            int, tuple[float, tuple[SkinModEntry, ...]]
        ] = {}
        self.mods_root.mkdir(parents=True, exist_ok=True)
        self._ensure_mods_root_layout()

    def _choose_archive_destination(self, parent_dir: Path, base_name: str) -> tuple[str, Path]:
        max_name_length = min(
            self.MAX_MOD_NAME_LENGTH,
            self.MAX_WINDOWS_PATH_LENGTH - len(str(parent_dir)) - 1 - len(self.ARCHIVE_SUFFIX),
        )
        if max_name_length < 1:
            raise ValueError("The mods folder's path is too long for Windows")

        original_name = base_name
        suffix_number = 1
        while True:
            suffix = "" if suffix_number == 1 else f" ({suffix_number})"
            available_name_length = max_name_length - len(suffix)
            if available_name_length < 1:
                raise ValueError(
                    "Unable to create a unique Windows-safe name for "
                    "the selected mod"
                )

            candidate_base = base_name[:available_name_length].rstrip(" .")
            if not candidate_base:
                raise ValueError(
                    "The selected mod archive has no usable Windows-safe name"
                )
            mod_name = f"{candidate_base}{suffix}"
            archive = parent_dir / f"{mod_name}{self.ARCHIVE_SUFFIX}"
            taken = [parent_dir / mod_name, *(archive.with_suffix(s) for s in MOD_ARCHIVE_SUFFIXES),
                     *self.sidecar_paths(archive)]
            if (
                not any(_occupied(path) for path in taken)
                and saved_manifest.find_saved_mod(self.mods_root, archive, match_content=False) is None
            ):
                if mod_name != original_name:
                    log.warning(
                        "[MODS] Shortened mod name for Windows path limit: '%s' -> '%s'",
                        original_name,
                        mod_name,
                    )
                return mod_name, archive
            suffix_number += 1

    def _add_archive(
        self,
        source_path: str | Path,
        parent_dir: Path,
        targets: tuple[int, ...] = (),
        skin: bool = True,
        map_id: Optional[int] = None,
    ) -> AddedMod:
        source = Path(source_path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"Mod file not found: {source}")
        if source.suffix.lower() not in MOD_ARCHIVE_SUFFIXES:
            raise ValueError("Only .zip, .fantome and .modpkg mod files are supported")
        base_name = source.stem.strip()
        if not base_name or base_name in {".", ".."}:
            raise ValueError("The selected mod file has no usable name")

        picked_file_hash = None
        if skin:
            with source.open("rb") as stream:
                picked_file_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        parent_dir.mkdir(parents=True, exist_ok=True)
        mod_name, target = self._choose_archive_destination(parent_dir, base_name)
        if source.suffix.lower() == MODPKG_SUFFIX:
            target = target.with_suffix(MODPKG_SUFFIX)
        temporary = parent_dir / f"{self.IMPORT_TEMP_PREFIX}{uuid.uuid4().hex}.tmp"
        index_hash = None
        try:
            self._write_stored_archive(source, temporary, mod_name)
            if skin:
                index_hash = archive_index_hash(temporary)
            temporary.replace(target)
        finally:
            safe_remove_entry(temporary)
        image = self._write_image_sidecar(target)
        try:
            saved_manifest.add_saved_mod(self.mods_root, target, targets,
                                         source_hash=picked_file_hash, index_hash=index_hash, map_id=map_id)
        except Exception:
            for written in (target, image):
                if written is not None:
                    safe_remove_entry(written)
            raise
        self._champion_listing_cache.clear()
        return AddedMod(target, mod_name)

    def _write_stored_archive(self, source: Path, dest: Path, mod_name: str) -> None:
        if source.suffix.lower() == MODPKG_SUFFIX:
            check_modpkg(source)
            shutil.copyfile(source, dest)
            return
        names = check_mod_archive(source)
        if not names:
            raise ValueError("The selected mod archive contains no files")
        has_info = any(name.replace("\\", "/").lstrip("/").casefold() == _INFO_KEY for name in names)
        if not has_info:
            self._repack(source, dest, mod_name)
        else:
            shutil.copyfile(source, dest)

    def _repack(self, source: Path, dest: Path, mod_name: str) -> None:
        with tempfile.TemporaryDirectory(
            prefix=self.IMPORT_TEMP_PREFIX, dir=str(dest.parent), ignore_cleanup_errors=True,
        ) as unpacked:
            unpacked_dir = Path(unpacked)
            extract_mod_archive(source, unpacked_dir)
            if not any(unpacked_dir.iterdir()):
                raise ValueError("The selected mod archive contains no files")
            write_fantome_zip(unpacked_dir, dest, metadata=True, name=mod_name)

    MAX_SIDECAR_IMAGE_BYTES = 32 * 1024 * 1024

    def _write_image_sidecar(self, archive: Path) -> Optional[Path]:
        try:
            with ModFiles(archive) as files:
                for member, suffix in _PREVIEW_IMAGES:
                    if not files.is_file(member):
                        continue
                    data = files.read(member)
                    if not 0 < len(data) <= self.MAX_SIDECAR_IMAGE_BYTES:
                        return None
                    image = archive.with_suffix(suffix)
                    with atomic_write(image, "wb", durable=False) as handle:
                        handle.write(data)
                    return image
        except (OSError, zipfile.BadZipFile) as exc:
            log.debug(f"[MODS] No preview image for {archive.name}: {exc}")
        return None

    @classmethod
    def sidecar_paths(cls, stored: Path) -> list[Path]:
        if stored.is_dir():
            return []
        return [
            stored.with_suffix(suffix)
            for suffix in (*cls.IMAGE_SIDECAR_SUFFIXES, cls.DESCRIPTION_SIDECAR_SUFFIX)
        ]

    def saved_mods(self, kind: Optional[str] = None) -> List[SavedMod]:
        return saved_manifest.iter_saved_mods(self.mods_root, kind)

    def saved_mod(self, relative_path: str) -> Optional[SavedMod]:
        return saved_manifest.find_saved_mod(self.mods_root, relative_path)

    def folder_mods(self) -> List[Path]:
        parents = []
        try:
            parents.extend(child for child in self.skins_dir.iterdir() if child.is_dir())
        except OSError:
            pass
        parents.extend(self.mods_root / category for category in self.MOD_CATEGORIES)
        folders = []
        for parent in parents:
            self._recover_conversions(parent)
            try:
                entries = sorted(parent.iterdir(), key=lambda p: p.name.lower())
            except OSError:
                continue
            folders.extend(
                entry for entry in entries
                if not entry.name.startswith(".") and entry.is_dir() and not is_junction(entry)
            )
        return folders

    def _recover_conversions(self, parent: Path) -> None:
        try:
            leftovers = [
                entry for entry in parent.iterdir()
                if entry.name.startswith((self.CONVERT_TEMP_PREFIX, self.IMPORT_TEMP_PREFIX))
            ]
        except OSError:
            return
        for entry in leftovers:
            if entry.name.endswith(".tmp") and entry.is_file():
                safe_remove_entry(entry)
            elif self._set_aside_by_a_repair(entry):
                continue
            elif entry.name.endswith(".old") and entry.is_dir():
                name = entry.name[len(self.CONVERT_TEMP_PREFIX):-len(".old")]
                original = parent / name
                if (parent / f"{name}{self.ARCHIVE_SUFFIX}").is_file():
                    safe_remove_entry(entry)
                elif not original.exists():
                    try:
                        entry.rename(original)
                    except OSError as exc:
                        log.warning(f"[MODS] Could not restore the mod folder {name}: {exc}")

    @classmethod
    def _set_aside_by_a_repair(cls, entry: Path) -> bool:
        return entry.name.startswith(cls.IMPORT_TEMP_PREFIX)

    def convert_folder_mod(self, folder: Path) -> Optional[Path]:
        archive = folder.with_name(f"{folder.name}{self.ARCHIVE_SUFFIX}")
        if archive.exists():
            log.warning(f"[MODS] {folder.name} stays a folder: {archive.name} already exists")
            return None
        expected = _folder_file_sizes(folder)
        if not expected:
            log.info(f"[MODS] {folder.name} holds no files: left as it is")
            return None
        temporary = folder.with_name(f"{self.CONVERT_TEMP_PREFIX}{folder.name}.tmp")
        previous = folder.with_name(f"{self.CONVERT_TEMP_PREFIX}{folder.name}.old")
        has_info = "meta/info.json" in {relative.casefold() for relative in expected}
        try:
            write_fantome_zip(folder, temporary, metadata=not has_info)
            _check_packed(temporary, expected, added_metadata=not has_info)
        except Exception:
            safe_remove_entry(temporary)
            raise
        sidecars = []
        try:
            for member, suffix in _PREVIEW_IMAGES:
                image = folder.joinpath(*member.split("/"))
                if image.is_file():
                    sidecars.append(archive.with_suffix(suffix))
                    shutil.copyfile(image, sidecars[-1])
                    break
            description = folder / "description.txt"
            if description.is_file():
                sidecars.append(archive.with_suffix(self.DESCRIPTION_SIDECAR_SUFFIX))
                shutil.copyfile(description, sidecars[-1])
            folder.rename(previous)
        except OSError:
            for path in (temporary, *sidecars):
                safe_remove_entry(path)
            raise
        try:
            temporary.replace(archive)
        except OSError:
            previous.rename(folder)
            for path in (temporary, *sidecars):
                safe_remove_entry(path)
            raise
        safe_remove_entry(previous)
        return archive

    def _ensure_mods_root_layout(self) -> None:
        for category in self.ROOT_CATEGORIES:
            (self.mods_root / category).mkdir(parents=True, exist_ok=True)

        try:
            for entry in self.mods_root.iterdir():
                if not entry.is_dir():
                    continue
                if entry.name in self.ROOT_CATEGORIES:
                    continue
                try:
                    shutil.rmtree(entry, ignore_errors=True)
                    log.info("[ModStorage] Removed unknown mods category folder: %s", entry)
                except Exception as exc:
                    log.warning("[ModStorage] Failed to remove unknown mods folder %s: %s", entry, exc)
        except Exception as exc:
            log.warning("[ModStorage] Failed to scan mods root %s: %s", self.mods_root, exc)

    @property
    def skins_dir(self) -> Path:
        return self.mods_root / self.CATEGORY_SKINS

    def get_skin_dir(self, skin_id: int | str) -> Path:
        return self.skins_dir / str(skin_id)

    def get_champion_dir(self, champion_id: int | str) -> Path:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        return self.get_skin_dir(champion_id_int * 1000)

    def set_champion_target_ids(
        self,
        champion_id: int | str,
        skin_ids: object,
        mod_name: Optional[str] = None,
    ) -> Path:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        targets = normalize_target_ids(skin_ids)
        if not targets:
            raise ValueError("At least one target skin ID is required")

        champion_dir = self.get_champion_dir(champion_id_int)
        champion_dir.mkdir(parents=True, exist_ok=True)
        saved_manifest.set_targets(champion_dir, targets, str(mod_name) if mod_name else None)
        self._champion_listing_cache.pop(champion_id_int, None)
        return champion_dir / self.TARGET_METADATA

    MAX_DISPLAY_NAME_LENGTH = 100

    def set_champion_mod_display_name(
        self,
        champion_id: int | str,
        display_name: str,
        mod_name: Optional[str] = None,
        relative_path: Optional[str] = None,
    ) -> str:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        identity = relative_path or (mod_name and f"{self.CATEGORY_SKINS}/{champion_id_int * 1000}/{mod_name}")
        with self._storage_lock:
            mod = self.saved_mod(identity) if identity else None
            if mod is None or mod.storage_id is None or get_champion_id_from_skin_id(mod.storage_id) != champion_id_int:
                mod = None
            return self._set_display_name(mod, display_name)

    def set_category_mod_display_name(
        self,
        category: str,
        mod_name: str,
        display_name: str,
    ) -> str:
        if category not in self.MOD_CATEGORIES:
            raise ValueError(f"Unsupported mod category: {category}")
        if not mod_name:
            raise ValueError("Mod name is required")
        with self._storage_lock:
            return self._set_display_name(self.saved_mod(f"{category}/{mod_name}"), display_name)

    def _set_display_name(self, mod: Optional[SavedMod], display_name: str) -> str:
        clean_name = str(display_name or "").strip()[: self.MAX_DISPLAY_NAME_LENGTH]
        if not clean_name:
            raise ValueError("Display name cannot be empty")
        if mod is None:
            raise ValueError("Mod not found in manifest")
        if not saved_manifest.update_saved_mod(self.mods_root, mod.identity, displayName=clean_name):
            raise ValueError("The mod's manifest could not be updated")
        self._champion_listing_cache.clear()
        return clean_name

    def import_mod_file(
        self,
        champion_id: int | str,
        source_path: str | Path,
        skin_ids: object,
    ) -> AddedMod:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        targets = normalize_target_ids(skin_ids)
        if not targets:
            raise ValueError("At least one target skin ID is required")
        return self._add_archive(source_path, self.get_champion_dir(champion_id_int), targets)

    @staticmethod
    def manifest_entry(mod_path: Path) -> Optional[Mapping[str, object]]:
        skin = saved_manifest.stored_skin(mod_path)
        return skin.metadata if skin is not None else None

    @staticmethod
    def _is_unsafe_mod_identity(value: object) -> bool:
        name = str(value or "").strip().replace("\\", "/")
        if not name or name in {".", ".."}:
            return True
        return any(part in {".", ".."} for part in name.split("/"))

    def _delete_saved_mod(self, mod: SavedMod) -> bool:
        stored = mod.dalia_copy
        staged = None
        if stored is not None and _occupied(stored):
            folder = Path(tempfile.mkdtemp(prefix=".rose-delete-", dir=stored.parent))
            staged = folder / stored.name
            try:
                stored.rename(staged)
            except OSError as exc:
                safe_remove_entry(folder)
                log.warning("[MODS] Could not remove %s: %s", mod.name, exc)
                return False

        removed = False
        try:
            removed = saved_manifest.remove_saved_mod(self.mods_root, mod)
        finally:
            if staged is not None:
                if not removed:
                    try:
                        staged.rename(stored)
                    except OSError:
                        log.exception("[MODS] Could not restore %s. The copy is at %s", stored, staged)
                        raise
                safe_remove_entry(staged.parent)
                if _occupied(staged.parent):
                    log.warning("[MODS] A removed mod's files could not be cleaned up at %s", staged.parent)
        if not removed:
            return False
        for suffix in (*self.IMAGE_SIDECAR_SUFFIXES, self.DESCRIPTION_SIDECAR_SUFFIX):
            _remove_sidecar_file(mod.sidecar(suffix))
        return True

    def delete_champion_mod(
        self,
        champion_id: int | str,
        mod_name: Optional[str] = None,
        relative_path: Optional[str] = None,
    ) -> bool:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        if not relative_path and not mod_name:
            return False
        identity = relative_path or f"{self.CATEGORY_SKINS}/{champion_id_int * 1000}/{mod_name}"
        with self._storage_lock:
            mod = self.saved_mod(identity)
            if mod is None or mod.storage_id is None or get_champion_id_from_skin_id(mod.storage_id) != champion_id_int:
                return False
            deleted = self._delete_saved_mod(mod)
            self._champion_listing_cache.pop(champion_id_int, None)
        return deleted

    def set_champion_mod_image(
        self,
        champion_id: int | str,
        relative_path: str,
        image_data: bytes | Path,
    ) -> Path:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            raise ValueError(f"Invalid champion ID: {champion_id}")
        if not isinstance(relative_path, str) or self._is_unsafe_mod_identity(relative_path):
            raise ValueError("Invalid skin mod path")
        if isinstance(image_data, Path):
            try:
                image_size = image_data.stat().st_size
                if image_size <= 0 or image_size > self.MAX_MOD_IMAGE_BYTES:
                    raise ValueError("The image must be between 1 byte and 5 MB")
                with image_data.open("rb") as stream:
                    image_data = stream.read(self.MAX_MOD_IMAGE_BYTES + 1)
            except OSError as exc:
                raise ValueError(f"Could not read the selected image: {exc}") from exc
        if not isinstance(image_data, bytes) or not image_data:
            raise ValueError("A PNG image is required")
        if len(image_data) > self.MAX_MOD_IMAGE_BYTES:
            raise ValueError("The image must be 5 MB or smaller")
        if not image_data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("The selected file is not a PNG image")

        with self._storage_lock:
            mod = self.saved_mod(relative_path)
            if mod is None or mod.storage_id is None:
                raise ValueError("Skin mod folder was not found")
            if get_champion_id_from_skin_id(mod.storage_id) != champion_id_int:
                raise ValueError("Skin mod does not belong to the selected champion")

            target = mod.own_folder
            if target is None:
                image_path = mod.sidecar(".png")
                with atomic_write(image_path, "wb", durable=False) as handle:
                    handle.write(image_data)
                safe_remove_entry(mod.sidecar(".webp"))
                self._champion_listing_cache.pop(champion_id_int, None)
                return image_path

            meta_dir = target / "META"
            meta_dir.mkdir(exist_ok=True)
            resolved_meta = meta_dir.resolve()
            resolved_target = target.resolve()
            if resolved_meta.parent != resolved_target:
                raise ValueError("Skin mod META folder must stay inside the mod folder")

            image_path = meta_dir / "image.png"
            with atomic_write(image_path, "wb", durable=False) as handle:
                handle.write(image_data)

            self._champion_listing_cache.pop(champion_id_int, None)
            return image_path

    def delete_category_mod(self, category: str, mod_name: str) -> bool:
        if category not in self.MOD_CATEGORIES:
            raise ValueError(f"Unsupported mod category: {category}")
        if not mod_name:
            return False
        with self._storage_lock:
            mod = self.saved_mod(f"{category}/{mod_name}")
            return mod is not None and self._delete_saved_mod(mod)

    def import_category_mod_file(
        self,
        category: str,
        source_path: str | Path,
        map_id: Optional[int] = None,
    ) -> AddedMod:
        if category not in self.MOD_CATEGORIES:
            raise ValueError(f"Unsupported mod category: {category}")
        return self._add_archive(source_path, self.mods_root / category, skin=False, map_id=map_id)

    def list_mods_for_skin(self, skin_id: int | str) -> List[SkinModEntry]:
        skin_id_int = self._to_int(skin_id)
        if skin_id_int is None:
            return []
        champion_id = get_champion_id_from_skin_id(skin_id_int)
        if champion_id is None:
            return []
        return [
            entry
            for entry in self.list_mods_for_champion(champion_id)
            if skin_id_int in entry.target_skin_ids
        ]

    def list_mods_for_champion(self, champion_id: int | str) -> List[SkinModEntry]:
        champion_id_int = self._to_int(champion_id)
        if champion_id_int is None or champion_id_int <= 0:
            return []

        cached = self._champion_listing_cache.get(champion_id_int)
        if cached is not None:
            cached_at, cached_entries = cached
            if time.monotonic() - cached_at < self.CHAMPION_LIST_CACHE_SECONDS:
                return list(cached_entries)

        entries = tuple(
            SkinModEntry(
                champion_id=champion_id_int,
                skin_id=mod.storage_id,
                mod_name=mod.name,
                path=mod.path(self.mods_root),
                updated_at=mod.updated_at,
                description=self._read_mod_description(mod),
                target_skin_ids=mod.target_skin_ids,
                display_name=mod.display_name,
                source=mod.source,
                image_files=mod.image_paths(),
            )
            for mod in saved_manifest.iter_saved_mods(self.mods_root, self.CATEGORY_SKINS, champion_id=champion_id_int)
        )
        self._champion_listing_cache[champion_id_int] = (time.monotonic(), entries)
        return list(entries)

    def has_mods_for_skin(self, skin_id: int | str) -> bool:
        return bool(self.list_mods_for_skin(skin_id))

    def categories_with_mods(self) -> List[str]:
        kinds = {mod.kind for mod in self.saved_mods()}
        return [category for category in self.ROOT_CATEGORIES if category in kinds]

    def list_mods_for_category(self, category: str) -> List[dict]:
        if category not in self.MOD_CATEGORIES:
            return []
        with self._storage_lock:
            return [
                {
                    "id": mod.identity,
                    "name": mod.name,
                    "displayName": mod.display_name,
                    "path": mod.identity,
                    "updatedAt": mod.updated_at,
                    "description": self._read_mod_description(mod),
                    **({"map": self.map_of(mod)} if category == self.CATEGORY_MAPS else {}),
                    **mod.source.plugin_fields(),
                }
                for mod in saved_manifest.iter_saved_mods(self.mods_root, category)
            ]

    @staticmethod
    def map_of(mod: SavedMod) -> Optional[int]:
        picked = mod.metadata.get(saved_manifest.MAP_ID)
        if isinstance(picked, int) and not isinstance(picked, bool):
            return picked
        copy = mod.dalia_copy
        if copy is not None and copy.is_file():
            from injection.wadalign.mods import package_maps

            maps = package_maps(copy)
            if len(maps) == 1:
                return maps[0]
        return None

    @staticmethod
    def _to_int(value: int | str) -> Optional[int]:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @classmethod
    def _read_mod_description(cls, mod: SavedMod) -> Optional[str]:
        folder = mod.own_folder
        if folder is not None:
            description_file = folder / "description.txt"
        else:
            description_file = mod.sidecar(cls.DESCRIPTION_SIDECAR_SUFFIX)
        try:
            return description_file.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return None
        except Exception as exc:
            log.debug(f"[ModStorage] Unable to read descriptor {description_file}: {exc}")
            return None
