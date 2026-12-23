import time
from typing import Callable

try:
    import psutil
    PSUTIL_AVAILABLE = True
    STATUS_STOPPED = psutil.STATUS_STOPPED
    NoSuchProcess = psutil.NoSuchProcess
    AccessDenied = psutil.AccessDenied
except ImportError:
    PSUTIL_AVAILABLE = False
    psutil = None
    STATUS_STOPPED = 'stopped'
    NoSuchProcess = Exception
    AccessDenied = PermissionError

from config import GAME_EXECUTABLE_NAMES
from utils.core.logging import get_logger

log = get_logger()
_GAME_PROCESS_NAMES = frozenset(name.lower() for name in GAME_EXECUTABLE_NAMES)
CLIENT_OUTAGE_GRACE_S = 180.0
CHAMP_SELECT_OUTAGE_GRACE_S = 60.0
_CHAMP_SELECT_PHASES = ("ChampSelect", "FINALIZATION")


def make_game_ended_callback(state, clock: Callable[[], float] = time.monotonic) -> Callable[[], bool]:
    has_been_in_progress = False
    in_champ_select = getattr(state, "phase", None) in _CHAMP_SELECT_PHASES
    outage_since = None

    def game_ended_callback() -> bool:
        nonlocal has_been_in_progress, in_champ_select, outage_since
        if getattr(state, "stop", False):
            return True
        phase = state.phase
        if phase == "InProgress":
            has_been_in_progress = True
            outage_since = None
            return False
        if not has_been_in_progress:
            if phase in _CHAMP_SELECT_PHASES:
                in_champ_select = True
                outage_since = None
                return False
            if phase in ("GameStart", "Reconnect"):
                in_champ_select = False
            if not in_champ_select:
                return False
            if phase in (None, "None"):
                if outage_since is None:
                    outage_since = clock()
                return clock() - outage_since >= CHAMP_SELECT_OUTAGE_GRACE_S
            return True
        if phase is None:
            if outage_since is None:
                outage_since = clock()
            return clock() - outage_since >= CLIENT_OUTAGE_GRACE_S
        outage_since = None
        return phase not in ("Reconnect", "GameStart")

    return game_ended_callback


def resume_orphaned_game() -> int:
    if not PSUTIL_AVAILABLE:
        return 0
    resumed = 0
    try:
        processes = list(psutil.process_iter(['name', 'pid']))
    except Exception as e:
        log.warning(f"[monitor] Could not look for a suspended game: {e}")
        return 0
    for proc in processes:
        if (proc.info.get('name') or '').lower() not in _GAME_PROCESS_NAMES:
            continue
        try:
            if proc.status() != STATUS_STOPPED:
                continue
            proc.resume()
            resumed += 1
            log.warning(f"[monitor] Resumed a game left suspended (PID={proc.info['pid']})")
        except (NoSuchProcess, AccessDenied) as e:
            log.warning(f"[monitor] Could not resume the suspended game (PID={proc.info['pid']}): {e}")
    return resumed
