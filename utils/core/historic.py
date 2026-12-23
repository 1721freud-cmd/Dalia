from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, Optional, Union

from utils.core.atomic_file import atomic_write
from utils.core.logging import get_logger
from utils.core.paths import get_user_data_dir

log = get_logger()

_write_lock = threading.RLock()


def _write_json(path: Path, data: dict) -> None:
    with atomic_write(path) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _historic_file_path() -> Path:
    data_dir = get_user_data_dir()
    return data_dir / "historic.json"


def _historic_target_file_path() -> Path:
    data_dir = get_user_data_dir()
    return data_dir / "historic_targets.json"


def _load_historic_target_map(strict: bool = False) -> Dict[str, int]:
    try:
        p = _historic_target_file_path()
        if not p.exists():
            return {}
        with p.open("r", encoding="utf-8") as f:
            raw = f.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}

        result: Dict[str, int] = {}
        for key, value in data.items():
            try:
                target_id = int(value)
                if target_id > 0:
                    result[str(int(key))] = target_id
            except (TypeError, ValueError):
                continue
        return result
    except Exception as e:
        if strict and isinstance(e, OSError):
            raise
        log.warning(f"[HISTORIC] Could not read the saved custom mod targets: {e}")
        return {}


def load_historic_target_map() -> Dict[str, int]:
    return _load_historic_target_map()


def get_historic_target_for_champion(champion_id: int) -> Optional[int]:
    return load_historic_target_map().get(str(int(champion_id)))


def write_historic_target(champion_id: int, target_skin_id: int) -> None:
    try:
        target_id = int(target_skin_id)
        if target_id <= 0:
            return
        with _write_lock:
            targets = _load_historic_target_map(strict=True)
            targets[str(int(champion_id))] = target_id
            _write_json(_historic_target_file_path(), targets)
    except Exception as e:
        log.warning(f"[HISTORIC] Could not save target {target_skin_id} for champion {champion_id}: {e}")


def clear_historic_target(champion_id: int) -> None:
    try:
        with _write_lock:
            targets = _load_historic_target_map(strict=True)
            if str(int(champion_id)) not in targets:
                return
            targets.pop(str(int(champion_id)), None)
            _write_json(_historic_target_file_path(), targets)
    except Exception as e:
        log.warning(f"[HISTORIC] Could not clear target for champion {champion_id}: {e}")


def _load_historic_map(strict: bool = False) -> Dict[str, Union[int, str]]:
    try:
        p = _historic_file_path()
        if not p.exists():
            return {}
        with p.open("r", encoding="utf-8") as f:
            raw = f.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        if isinstance(data, dict):
            result: Dict[str, Union[int, str]] = {}
            for k, v in data.items():
                try:
                    key = str(int(k))
                    if isinstance(v, int):
                        result[key] = int(v)
                    elif isinstance(v, str):
                        result[key] = str(v)
                except Exception:
                    continue
            return result
        return {}
    except Exception as e:
        if strict and isinstance(e, OSError):
            raise
        log.warning(f"[HISTORIC] Could not read the saved skins: {e}")
        return {}


def load_historic_map() -> Dict[str, Union[int, str]]:
    return _load_historic_map()


def get_historic_skin_for_champion(champion_id: int) -> Optional[Union[int, str]]:
    m = load_historic_map()
    key = str(int(champion_id))
    return m.get(key)


def write_historic_entry(champion_id: int, skin_or_chroma_id: Union[int, str]) -> None:
    with _write_lock:
        try:
            m = _load_historic_map(strict=True)
            m[str(int(champion_id))] = skin_or_chroma_id
            _write_json(_historic_file_path(), m)
        except Exception as e:
            log.warning(f"[HISTORIC] Could not save entry for champion {champion_id}: {e}")


def clear_historic_entry(champion_id: int) -> None:
    try:
        with _write_lock:
            m = _load_historic_map(strict=True)
            key = str(int(champion_id))
            if key in m:
                m.pop(key, None)
                _write_json(_historic_file_path(), m)
    except Exception as e:
        log.warning(f"[HISTORIC] Could not clear entry for champion {champion_id}: {e}")
    clear_historic_target(champion_id)


def rename_mod_paths(renamed: Dict[str, str]) -> int:
    wanted = {old.replace("\\", "/").casefold(): new for old, new in renamed.items()}
    if not wanted:
        return 0
    with _write_lock:
        m = _load_historic_map(strict=True)
        changed = 0
        for key, value in m.items():
            path = get_custom_mod_path(value)
            new = wanted.get(path.replace("\\", "/").casefold()) if path else None
            if new:
                m[key] = f"path:{new}"
                changed += 1
        if changed:
            _write_json(_historic_file_path(), m)
    return changed


def is_custom_mod_path(value: Union[int, str]) -> bool:
    return isinstance(value, str) and value.startswith("path:")


def get_custom_mod_path(value: Union[int, str]) -> Optional[str]:
    if is_custom_mod_path(value):
        return value[5:]
    return None
