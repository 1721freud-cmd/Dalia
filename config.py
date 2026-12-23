import io
import shutil
import sys
import threading
import logging
from typing import TYPE_CHECKING, Optional, Tuple
from pathlib import Path
import configparser

from utils.core.atomic_file import atomic_write
from utils.core.paths import get_user_data_dir

log = logging.getLogger(__name__)


APP_VERSION = "1.2"
APP_USER_AGENT = f"Dalia/{APP_VERSION}"
GAME_EXECUTABLE_NAMES = ("League of Legends.exe", "League of Legends (TM) Client.exe")

_CONFIG = configparser.ConfigParser(interpolation=None)
_CONFIG_LOCK = threading.Lock()
_CONFIG_MTIME: float = 0.0


def get_config_file_path() -> Path:
    config_dir = get_user_data_dir()
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir / "config.ini"


_CONFIG_ENCODING = "mbcs" if sys.platform == "win32" else "utf-8"


def _decode_config(data: bytes) -> str:
    if data.startswith(b"\xff\xfe"):
        return data.decode("utf-16")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    lines = []
    for line in data.split(b"\n"):
        line = line.rstrip(b"\r")
        try:
            lines.append(line.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(line.decode(_CONFIG_ENCODING, errors="replace"))
    return "\n".join(lines)


def read_config_file(config: configparser.ConfigParser, path: Path) -> None:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return
    config.read_string(_decode_config(data), source=str(path))


def write_config_file(config: configparser.ConfigParser, path: Path) -> None:
    text = io.StringIO()
    config.write(text)
    data = text.getvalue().replace("\n", "\r\n").encode(_CONFIG_ENCODING, errors="replace")

    try:
        with atomic_write(path, "wb") as fh:
            fh.write(data)
    except PermissionError:
        path.write_bytes(data)


def _reload_config() -> None:
    global _CONFIG, _CONFIG_MTIME
    config_path = get_config_file_path()

    if not config_path.exists():
        legacy_path = Path("config.ini")
        if legacy_path.exists():
            try:
                shutil.copy2(legacy_path, config_path)
            except Exception as e:
                log.debug(f"Failed to migrate legacy config: {e}")

    try:
        current_mtime = config_path.stat().st_mtime
    except OSError:
        current_mtime = 0.0

    with _CONFIG_LOCK:
        if current_mtime == _CONFIG_MTIME and _CONFIG.sections():
            return

        fresh = configparser.ConfigParser(interpolation=None)
        if config_path.exists():
            try:
                read_config_file(fresh, config_path)
            except Exception as e:
                log.warning(f"Failed to read config file, keeping the previous settings: {e}")
                _CONFIG_MTIME = current_mtime
                return
        _CONFIG, _CONFIG_MTIME = fresh, current_mtime


_reload_config()


def get_config_option(section: str, option: str, fallback: Optional[str] = None) -> Optional[str]:
    _reload_config()
    config = _CONFIG
    if config.has_option(section, option):
        return config.get(section, option)
    return fallback


def get_config_float(section: str, option: str, fallback: float) -> float:
    value = get_config_option(section, option)
    if value is None:
        return fallback
    try:
        return float(value)
    except ValueError:
        return fallback


def set_config_option(section: str, option: str, value: str) -> None:
    config_path = get_config_file_path()
    config = configparser.ConfigParser(interpolation=None)
    if config_path.exists():
        try:
            read_config_file(config, config_path)
        except Exception as e:
            log.warning(f"Not saving [{section}] {option}: config file could not be read: {e}")
            return
    if section not in config:
        config.add_section(section)
    config.set(section, option, value)
    try:
        write_config_file(config, config_path)
    except Exception as e:
        log.warning(f"Failed to write config file: {e}")


SKIN_NAME_MIN_SIMILARITY = 0.7
LATE_LOCK_SKIN_CACHE_MAX_AGE_S = 5.0


PHASE_POLL_INTERVAL_DEFAULT = 0.5
PHASE_POLL_INTERVAL_INGAME = 2.0
PHASE_HZ_DEFAULT = 2.0

CHAMP_POLL_INTERVAL = 0.25

LCU_MONITOR_INTERVAL = 1.0
LCU_MONITOR_INTERVAL_INGAME = 3.0

MAIN_LOOP_SLEEP = 0.016
MAIN_LOOP_IDLE_SLEEP = 0.05


WS_PING_INTERVAL_DEFAULT = 20
WS_PING_TIMEOUT_DEFAULT = 10
WS_RECONNECT_DELAY = 1.0
WS_RECONNECT_MAX_DELAY = 15.0
WS_RECONNECT_FAST_ATTEMPTS = 30
WS_RECONNECT_JITTER = 0.25

WS_PROBE_ITERATIONS = 8
WS_PROBE_SLEEP_MS = 60
WS_PROBE_WINDOW_MS = 480


TIMER_HZ_DEFAULT = 1000
TIMER_HZ_MIN = 10
TIMER_HZ_MAX = 2000
TIMER_POLL_PERIOD_S = 0.2
FALLBACK_LOADOUT_MS_DEFAULT = 0

SKIN_THRESHOLD_MS_DEFAULT = 300
INJECTION_THRESHOLD_MIN_S = 0.35
INJECTION_THRESHOLD_MAX_S = 2.0
INJECTION_THRESHOLD_DEFAULT_S = 0.5


def clamp_injection_threshold(value) -> float:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return INJECTION_THRESHOLD_DEFAULT_S
    if seconds != seconds:
        return INJECTION_THRESHOLD_DEFAULT_S
    return max(INJECTION_THRESHOLD_MIN_S, min(INJECTION_THRESHOLD_MAX_S, seconds))
BASE_SKIN_VERIFICATION_WAIT_S = 0.15


RATE_LIMIT_MIN_INTERVAL = 1.0
RATE_LIMIT_REQUEST_TIMEOUT = 30
RATE_LIMIT_STREAM_TIMEOUT = 60

RATE_LIMIT_LOW_THRESHOLD = 10
RATE_LIMIT_WARNING_50 = 50
RATE_LIMIT_WARNING_100 = 100
RATE_LIMIT_INITIAL = 5000

RATE_LIMIT_DELAY_LOW = 2.0
RATE_LIMIT_DELAY_MEDIUM = 1.0
RATE_LIMIT_DELAY_HIGH = 0.5

RATE_LIMIT_BACKOFF_MULTIPLIER = 1.5


LOG_MAX_FILE_SIZE_MB_DEFAULT = 10
LOG_CHUNK_SIZE = 8192
LOG_SEPARATOR_WIDTH = 80


PROCESS_TERMINATE_TIMEOUT_S = 5
PROCESS_TERMINATE_WAIT_S = 0.3
THREAD_JOIN_TIMEOUT_S = 2
THREAD_FORCE_EXIT_TIMEOUT_S = 4
INJECTION_LOCK_TIMEOUT_S = 2.0

MAIN_LOOP_STALL_THRESHOLD_S = 5.0
MAIN_LOOP_FORCE_QUIT_TIMEOUT_S = 2.0
CHROMA_PANEL_PROCESSING_THRESHOLD_S = 1.0


LCU_API_TIMEOUT_S = 2.0
LCU_GET_CACHE_TTL_S = 0.2
LCU_SKIN_SCRAPER_TIMEOUT_S = 3.0
CHROMA_DOWNLOAD_TIMEOUT_S = 10
DEFAULT_SKIN_DOWNLOAD_TIMEOUT_S = 30
SKIN_DOWNLOAD_STREAM_TIMEOUT_S = 60


TRAY_INIT_SLEEP_S = 0.2
PROCESS_MONITOR_SLEEP_S = 0.5
WINDOW_CHECK_SLEEP_S = 1
API_POLITENESS_DELAY_S = 0.5
CONSOLE_BUFFER_CLEAR_INTERVAL_S = 0.5


TRAY_READY_MAX_WAIT_S = 5.0
TRAY_READY_CHECK_INTERVAL_S = 0.1
TRAY_THREAD_JOIN_TIMEOUT_S = 2.0

TRAY_ICON_WIDTH = 128
TRAY_ICON_HEIGHT = 128
TRAY_ICON_ELLIPSE_COORDS = [16, 16, 112, 112]
TRAY_ICON_BORDER_WIDTH = 4

TRAY_ICON_FONT_SIZE = 40
TRAY_ICON_TEXT_X = 36
TRAY_ICON_TEXT_Y = 44
TRAY_ICON_DOT_SIZE = 70


WINDOWS_PROCESS_QUERY = 0x1000

WINDOWS_SW_HIDE = 0

WINDOWS_MB_ICONERROR = 0x10

WINDOWS_DPI_AWARENESS_SYSTEM = 1


LOCK_FILE_NAME = "rose.lock"

_IS_DEV_BUILD = bool(getattr(sys, "frozen", False)) and (
    "daliadev" in Path(sys.executable).stem.lower() or "dalia-dev" in Path(sys.executable).stem.lower()
)
SINGLE_INSTANCE_MUTEX_NAME = r"Local\RoseDevSingleInstance" if _IS_DEV_BUILD else r"Local\RoseSingleInstance"

LOG_FILE_PATTERN = "dalia_*.log*"
UPDATER_LOG_FILE_PATTERN = "log_updater_*.log*"
LOG_TIMESTAMP_FORMAT = "%d-%m-%Y_%H-%M-%S"


INTERESTING_PHASES = {
    "Lobby",
    "Matchmaking", 
    "ReadyCheck",
    "ChampSelect",
    "FINALIZATION",
    "GameStart",
    "InProgress",
    "EndOfGame"
}


DEFAULT_VERBOSE = True
DEFAULT_DOWNLOAD_SKINS = True
DEFAULT_FORCE_UPDATE_SKINS = False
