import re
from pathlib import Path
from typing import Optional

JADE_GAME_MODE = "JADE"
CLASSIC_CHAMPION_ID_OFFSET = 60_000
CLASSIC_SKIN_ID_OFFSET = CLASSIC_CHAMPION_ID_OFFSET * 1000

_INJECTION_NAME_RE = re.compile(r"^(skin|chroma)_(\d+)$")


def is_classic_game_mode(game_mode: Optional[str]) -> bool:
    return isinstance(game_mode, str) and game_mode.upper() == JADE_GAME_MODE


def to_classic_champion_id(champion_id: Optional[int]) -> Optional[int]:
    if champion_id is not None and 0 < champion_id < CLASSIC_CHAMPION_ID_OFFSET:
        return champion_id + CLASSIC_CHAMPION_ID_OFFSET
    return champion_id


def to_regular_skin_id(skin_id: Optional[int]) -> Optional[int]:
    if skin_id is not None and skin_id >= CLASSIC_SKIN_ID_OFFSET:
        return skin_id - CLASSIC_SKIN_ID_OFFSET
    return skin_id


def to_library_id(champion_dir: Path, skin_id: Optional[int]) -> Optional[int]:
    regular_id = to_regular_skin_id(skin_id)
    if regular_id != skin_id and (
        (champion_dir / str(regular_id)).is_dir()
        or any(champion_dir.glob(f"*/{regular_id}"))
    ):
        return regular_id
    return skin_id


def to_library_skin_name(champion_dir: Path, skin_name: str) -> str:
    match = _INJECTION_NAME_RE.match(skin_name or "")
    if not match:
        return skin_name
    return f"{match.group(1)}_{to_library_id(champion_dir, int(match.group(2)))}"
