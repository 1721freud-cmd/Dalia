from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Iterable, Optional, Sequence

try:
    import psutil
except ImportError:
    psutil = None

from config import get_config_file_path, read_config_file, write_config_file
from utils.core.logging import get_logger
from utils.core.paths import get_app_dir, get_state_dir, get_user_data_dir

log = get_logger("pengu_loader")

_SESSION_FILE = get_state_dir() / 'pengu_session.json'
_CONFIG_FILE = get_config_file_path()
os.environ['DALIA_CONFIG_PATH'] = str(_CONFIG_FILE)

_ACTIVE_FLAG = get_state_dir() / "pengu_active.flag"
_LEGACY_PENGU_LOGS = (
    "rose.log",
    "rose.log.old",
    "crash.log",
)
_PLUGIN_ENTRYPOINT = "index.js"
_PLUGIN_ENTRYPOINT_DISABLED = "index.js_"
_PLUGIN_ENTRYPOINT_BUNDLED_BACKUP = "index.js.bundled"


def _remove_legacy_pengu_logs(pengu_dir: Path) -> None:
    for filename in _LEGACY_PENGU_LOGS:
        path = pengu_dir / filename
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            log.debug("Could not remove legacy Pengu log %s: %s", path, exc)


def _sanitize_plugin_entrypoints(pengu_dir: Path) -> None:
    try:
        plugins_dir = pengu_dir / "plugins"
        if not plugins_dir.exists():
            return

        for plugin_dir in plugins_dir.iterdir():
            if not plugin_dir.is_dir():
                continue

            enabled = plugin_dir / _PLUGIN_ENTRYPOINT
            disabled = plugin_dir / _PLUGIN_ENTRYPOINT_DISABLED

            if not disabled.exists():
                continue

            if enabled.exists():
                backup = plugin_dir / _PLUGIN_ENTRYPOINT_BUNDLED_BACKUP
                try:
                    if backup.exists():
                        backup.unlink()
                    enabled.replace(backup)
                    log.info(
                        "Preserved disabled plugin state by parking %s to %s",
                        enabled,
                        backup,
                    )
                except Exception as exc:
                    try:
                        enabled.unlink()
                        log.info(
                            "Removed reintroduced entrypoint for disabled plugin: %s",
                            enabled,
                        )
                    except Exception:
                        log.debug(
                            "Failed to remove/park %s for disabled plugin (%s): %s",
                            plugin_dir.name,
                            enabled,
                            exc,
                        )
    except Exception as exc:
        log.debug("Failed to sanitize plugin entrypoints: %s", exc)


def _snapshot_plugin_enable_state(pengu_dir: Path) -> tuple[set[str], set[str]]:
    enabled: set[str] = set()
    disabled: set[str] = set()

    try:
        plugins_dir = pengu_dir / "plugins"
        if not plugins_dir.exists():
            return enabled, disabled

        for plugin_dir in plugins_dir.iterdir():
            if not plugin_dir.is_dir():
                continue

            enabled_entry = plugin_dir / _PLUGIN_ENTRYPOINT
            disabled_entry = plugin_dir / _PLUGIN_ENTRYPOINT_DISABLED

            if disabled_entry.exists():
                disabled.add(plugin_dir.name)
            elif enabled_entry.exists():
                enabled.add(plugin_dir.name)
    except Exception as exc:
        log.debug("Failed to snapshot plugin enable state: %s", exc)

    return enabled, disabled


def _restore_plugin_enable_state(pengu_dir: Path, enabled: set[str], disabled: set[str]) -> None:
    try:
        plugins_dir = pengu_dir / "plugins"
        if not plugins_dir.exists():
            return

        for plugin_name in enabled:
            plugin_dir = plugins_dir / plugin_name
            if not plugin_dir.is_dir():
                continue

            enabled_entry = plugin_dir / _PLUGIN_ENTRYPOINT
            disabled_entry = plugin_dir / _PLUGIN_ENTRYPOINT_DISABLED
            if enabled_entry.exists() and disabled_entry.exists():
                try:
                    disabled_entry.unlink()
                    log.info(
                        "Preserved enabled plugin state by removing bundled disabled entrypoint: %s",
                        disabled_entry,
                    )
                except Exception as exc:
                    log.debug(
                        "Failed to remove bundled disabled entrypoint for enabled plugin %s: %s",
                        plugin_name,
                        exc,
                    )

        _sanitize_plugin_entrypoints(pengu_dir)
    except Exception as exc:
        log.debug("Failed to restore plugin enable state: %s", exc)


def _get_bundled_pengu_dir() -> Optional[Path]:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / "Pengu Loader"
        if candidate.exists():
            return candidate

    if getattr(sys, 'frozen', False):
        app_dir = get_app_dir()
        candidate = app_dir / "_internal" / "Pengu Loader"
        if candidate.exists():
            return candidate
        candidate = app_dir / "Pengu Loader"
        if candidate.exists():
            return candidate

    repo_dir = Path(__file__).resolve().parent.parent
    candidate = repo_dir / "Pengu Loader"
    if candidate.exists():
        return candidate

    return None


def _resolve_pengu_dir() -> Path:
    if not getattr(sys, 'frozen', False):
        bundled = _get_bundled_pengu_dir()
        if bundled:
            _remove_legacy_pengu_logs(bundled)
            return bundled
        fallback_dir = get_app_dir() / "Pengu Loader"
        _remove_legacy_pengu_logs(fallback_dir)
        return fallback_dir

    bundled_dir = _get_bundled_pengu_dir()
    if not bundled_dir:
        log.warning("Bundled Pengu Loader directory not found in frozen build")
        return get_app_dir() / "Pengu Loader"

    runtime_dir = get_user_data_dir() / "Pengu Loader Dalia"
    
    try:
        runtime_dir.mkdir(parents=True, exist_ok=True)

        enabled_plugins, disabled_plugins = _snapshot_plugin_enable_state(runtime_dir)

        try:
            shutil.copytree(
                bundled_dir,
                runtime_dir,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("datastore"),
            )
        except shutil.Error as exc:
            if not ((runtime_dir / "Pengu Loader.exe").is_file() and (runtime_dir / "core.dll").is_file()):
                raise
            log.warning("Some Pengu Loader files are in use and were not updated: %s", exc)

        earlier_datastore = get_user_data_dir() / "Pengu Loader RESSEN" / "datastore"
        bundled_datastore = earlier_datastore if earlier_datastore.is_file() else bundled_dir / "datastore"
        runtime_datastore = runtime_dir / "datastore"
        if (not runtime_datastore.exists()) and bundled_datastore.exists():
            try:
                shutil.copy2(bundled_datastore, runtime_datastore)
            except Exception as exc:
                log.debug("Failed to seed Pengu Loader datastore: %s", exc)
        log.info("Synced Pengu Loader to runtime directory (preserving user files): %s", runtime_dir)

        _restore_plugin_enable_state(runtime_dir, enabled_plugins, disabled_plugins)

        _remove_legacy_pengu_logs(runtime_dir)

    except Exception as exc:
        log.error("Failed to copy Pengu Loader to runtime directory: %s", exc)
        return bundled_dir

    return runtime_dir


PENGU_DIR = _resolve_pengu_dir()
PENGU_EXE = PENGU_DIR / "Pengu Loader.exe"
_PENGU_LOG = PENGU_DIR / "pengu.log"
_CLI_TIMEOUT_S = 15.0
_LEAGUE_PROCESSES: set[str] = {
    'LeagueClient.exe', 'LeagueClientUx.exe',
    'LeagueClientUxRender.exe', 'League of Legends.exe',
    'League of Legends (TM) Client.exe',
}
_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
_operation_lock = threading.RLock()
_restart_pending: frozenset[int] = frozenset()


class PenguStatus(Enum):
    ACTIVE = 'active'
    INACTIVE = 'inactive'
    UNKNOWN = 'unknown'


@dataclass(frozen=True)
class CommandResult:
    args: tuple[str, ...]
    returncode: Optional[int]
    stdout: str = ''
    stderr: str = ''

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0


def _is_windows() -> bool:
    return sys.platform == 'win32'


def _is_available() -> bool:
    return _is_windows() and PENGU_EXE.exists()


def _read_log_tail(
    path: Path,
    *,
    max_lines: int = 120,
    max_chars: int = 32_000,
) -> str:
    try:
        path = Path(path)
        if max_lines <= 0 or max_chars <= 0:
            return ''
        if not path.is_file():
            return f'Pengu log is missing: {path}'

        max_bytes = min(max(4096, max_chars * 4), 1024 * 1024)
        with path.open('rb') as handle:
            handle.seek(0, os.SEEK_END)
            file_size = handle.tell()
            start = max(0, file_size - max_bytes)
            handle.seek(start)
            raw = handle.read(max_bytes)

        text = raw.decode('utf-8', errors='replace')
        if start > 0:
            newline = text.find('\n')
            text = text[newline + 1:] if newline >= 0 else ''

        lines = text.splitlines()
        if len(lines) > max_lines:
            lines = lines[-max_lines:]
        tail = '\n'.join(lines)
        if len(tail) > max_chars:
            tail = tail[-max_chars:]
        return tail or f'Pengu log is empty: {path}'
    except Exception as exc:
        return f'Pengu log could not be read: {path}: {exc}'


def is_available() -> bool:
    return _is_available()


def _cli_text(output) -> str:
    if not output:
        return ''
    if isinstance(output, str):
        return output
    for encoding in ('utf-8', 'mbcs', 'oem'):
        try:
            return output.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return output.decode('utf-8', errors='replace')


def _signed_exit_code(code: int) -> int:
    return code - 2**32 if code >= 2**31 else code


def _run_cli_result(args: Sequence[str], ok_codes: Iterable[int] = (0,)) -> Optional[CommandResult]:
    expected = tuple(ok_codes)
    command_args = tuple(str(arg) for arg in args)
    if not _is_available():
        log.warning('Pengu Loader executable is unavailable: %s', PENGU_EXE)
        return None

    command = [str(PENGU_EXE), *command_args]
    try:
        result = subprocess.run(
            command, cwd=str(PENGU_DIR), capture_output=True,
            check=False, creationflags=_CREATE_NO_WINDOW,
            timeout=_CLI_TIMEOUT_S,
        )
    except FileNotFoundError:
        log.error('Pengu Loader executable is missing at %s', PENGU_EXE)
        return None
    except subprocess.TimeoutExpired:
        log.error(
            'Pengu Loader CLI timed out after %.0fs: %s', _CLI_TIMEOUT_S, command
        )
        return None
    except OSError as exc:
        log.error('Failed to launch Pengu Loader CLI %s: %s', command, exc)
        return None

    stdout = _cli_text(result.stdout).strip()
    stderr = _cli_text(result.stderr).strip()
    returncode = result.returncode
    command_result = CommandResult(command_args, returncode, stdout, stderr)
    if returncode not in expected:
        signed = _signed_exit_code(returncode) if returncode is not None else None
        unsigned = (returncode & 0xFFFFFFFF) if returncode is not None else None
        log.error(
            'Pengu command failed: command=%s exit_code=%s signed_exit_code=%s hex=%s stdout=%r stderr=%r',
            ' '.join(command), returncode, signed,
            hex(unsigned) if unsigned is not None else None, stdout, stderr,
        )
        try:
            pengu_log_tail = _read_log_tail(_PENGU_LOG)
        except Exception as exc:
            pengu_log_tail = f'Pengu log tail could not be read: {_PENGU_LOG}: {exc}'
        log.error(
            'Pengu Loader log tail from %s:\n%s',
            _PENGU_LOG,
            pengu_log_tail,
        )
    else:
        if stdout:
            log.debug('Pengu Loader CLI stdout: %s', stdout)
        if stderr:
            log.debug('Pengu Loader CLI stderr: %s', stderr)
    return command_result


def _run_cli(args: Sequence[str], ok_codes: Iterable[int] = (0,)) -> bool:
    expected = tuple(ok_codes)
    result = _run_cli_result(args, expected)
    return result is not None and result.returncode in expected


def _is_league_running() -> bool:
    if not _is_windows() or psutil is None:
        return False
    try:
        for proc in psutil.process_iter(['name']):
            if proc.info.get('name') in _LEAGUE_PROCESSES:
                return True
    except (psutil.Error, OSError) as exc:
        log.debug('Failed to inspect running League processes: %s', exc)
    return False


def _close_loader_menu() -> None:
    if not _is_windows() or psutil is None:
        return
    current = os.getpid()
    try:
        for proc in psutil.process_iter(['pid', 'name']):
            if proc.info.get('name') != PENGU_EXE.name or proc.info.get('pid') == current:
                continue
            log.info('Closing the open Pengu Loader window (PID %s) so Dalia can toggle Pengu.', proc.info['pid'])
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except psutil.TimeoutExpired:
                proc.kill()
            except psutil.Error as exc:
                log.warning('Could not close Pengu Loader PID %s: %s', proc.info['pid'], exc)
    except (psutil.Error, OSError) as exc:
        log.debug('Failed to inspect running Pengu Loader processes: %s', exc)


def set_league_path(league_path: str) -> bool:
    if not _is_available():
        log.warning('Pengu Loader is unavailable; cannot set League path.')
        return False
    if not league_path or not league_path.strip():
        log.warning('Empty League path provided; skipping --set-league-path.')
        return False
    path = league_path.strip()
    log.info('Setting League path: executable=%s league_path=%s', PENGU_EXE, path)
    with _operation_lock:
        return _run_cli(['--set-league-path', path, '--silent'])


def get_status() -> PenguStatus:
    with _operation_lock:
        result = _run_cli_result(['--status', '--silent'], ok_codes=(0, 1))
    if result is None:
        return PenguStatus.UNKNOWN
    output = f'{result.stdout}\n{result.stderr}'.upper()
    if re.search(r'\bINACTIVE\b', output):
        return PenguStatus.INACTIVE
    if re.search(r'\bACTIVE\b', output):
        return PenguStatus.ACTIVE
    if result.returncode == 0:
        return PenguStatus.ACTIVE
    if result.returncode == 1:
        return PenguStatus.INACTIVE
    return PenguStatus.UNKNOWN


def activate() -> bool:
    with _operation_lock:
        _close_loader_menu()
        result = _run_cli_result(['--install', '--silent'])
        if result is None or not result.succeeded:
            log.error('Pengu activation failed.')
            return False
        status = get_status()
        if status is not PenguStatus.ACTIVE:
            log.error('Pengu activation command succeeded, but status is %s.', status.value)
            return False
        return True


def deactivate() -> bool:
    with _operation_lock:
        other = _hook_of_another_loader()
        if other is not None:
            log.info('The Pengu hook runs another loader (%s); leaving it on.', other)
            return True
        _close_loader_menu()
        result = _run_cli_result(['--uninstall', '--silent'])
        if result is None or not result.succeeded:
            log.error('Pengu deactivation failed.')
            return False
        status = get_status()
        if status is not PenguStatus.INACTIVE:
            log.error('Pengu deactivation command succeeded, but status is %s.', status.value)
            return False
        core = _registered_pengu_core()
        if core is not None and _is_bundled_copy(core) and core.parent.resolve() != PENGU_DIR.resolve():
            return _remove_hook(core)
        return True


def restart_client() -> bool:
    with _operation_lock:
        from config import GAME_EXECUTABLE_NAMES
        if _process_running(GAME_EXECUTABLE_NAMES):
            return False
        from lcu.core.lcu_connection import LCUConnection
        connection = LCUConnection()
        try:
            if not connection.ok:
                return False
            response = connection.session.get(
                connection.base + '/lol-gameflow/v1/gameflow-phase', timeout=3)
            if response.status_code != 200 or response.json() not in {'None', 'Lobby', 'EndOfGame'}:
                return False
            response = connection.session.post(
                connection.base + '/riotclient/kill-and-restart-ux', timeout=5)
            if 200 <= response.status_code < 300:
                log.info('League client UX restart accepted through LCU.')
                return True
            log.warning('League client UX restart returned HTTP %s.', response.status_code)
        except Exception as exc:
            log.warning('League client UX restart not confirmed (%s).', type(exc).__name__)
        finally:
            connection.session.close()
        return False


def _process_running(names: Iterable[str]) -> bool:
    if psutil is None:
        return True
    eligible = {name.lower() for name in names}
    try:
        return any((proc.info.get('name') or '').lower() in eligible
                   for proc in psutil.process_iter(['name']))
    except (psutil.Error, OSError):
        return True


def _process_ids(names: Iterable[str]) -> frozenset[int]:
    if psutil is None:
        return frozenset()
    eligible = {name.lower() for name in names}
    try:
        return frozenset(proc.info['pid'] for proc in psutil.process_iter(['pid', 'name'])
                         if (proc.info.get('name') or '').lower() in eligible)
    except (psutil.Error, OSError):
        return frozenset()


def _same_path(a: Optional[str], b: str) -> bool:
    return bool(a) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _ensure_loader_config() -> None:
    loader_dir = str(PENGU_DIR)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        read_config_file(parser, _CONFIG_FILE)
        if (parser.get('General', 'disabled', fallback=None) == '0'
                and _same_path(parser.get('General', 'loaderpath', fallback=None), loader_dir)):
            return
        log.info('Enabling the Pengu hook in %s (loaderpath=%s)', _CONFIG_FILE, loader_dir)
        if not parser.has_section('General'):
            parser.add_section('General')
        parser.set('General', 'disabled', '0')
        parser.set('General', 'loaderpath', loader_dir)
        write_config_file(parser, _CONFIG_FILE)
    except (OSError, configparser.Error) as exc:
        log.warning('Could not enable the Pengu hook in %s: %s', _CONFIG_FILE, exc)


def _write_active_flag() -> None:
    try:
        _ACTIVE_FLAG.parent.mkdir(parents=True, exist_ok=True)
        _ACTIVE_FLAG.write_text('active', encoding='utf-8')
    except OSError as exc:
        log.error('Failed to write legacy Pengu active flag %s: %s', _ACTIVE_FLAG, exc)


def _clear_active_flag() -> None:
    try:
        _ACTIVE_FLAG.unlink(missing_ok=True)
    except OSError as exc:
        log.warning('Failed to clear legacy Pengu active flag %s: %s', _ACTIVE_FLAG, exc)


def _read_session() -> Optional[dict[str, object]]:
    try:
        if not _SESSION_FILE.exists():
            return None
        data = json.loads(_SESSION_FILE.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError) as exc:
        log.error('Could not read Pengu session state %s: %s', _SESSION_FILE, exc)
        return None


def _write_session(was_active: bool, dalia_activated: bool) -> bool:
    record = {
        'version': 1,
        'rose_pid': os.getpid(),
        'pengu_was_active_before_rose': was_active,
        'rose_activated_pengu': dalia_activated,
        'activated_at': datetime.now().astimezone().isoformat(),
    }
    temporary = _SESSION_FILE.with_suffix(f'{_SESSION_FILE.suffix}.tmp')
    try:
        _SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        temporary.replace(_SESSION_FILE)
        return True
    except OSError as exc:
        log.error('Failed to write Pengu session state %s: %s', _SESSION_FILE, exc)
        return False


def _clear_session() -> None:
    try:
        _SESSION_FILE.unlink(missing_ok=True)
    except OSError as exc:
        log.warning('Failed to clear Pengu session state %s: %s', _SESSION_FILE, exc)


def _session_requires_deactivation(session: dict[str, object]) -> bool:
    return bool(session.get('rose_activated_pengu')) and not bool(
        session.get('pengu_was_active_before_rose')
    )


def recover_stale_session(*, adopt_active: bool = False) -> bool:
    with _operation_lock:
        session = _read_session()
        legacy = _ACTIVE_FLAG.exists()
        if session is None and not legacy:
            return False
        if session is not None:
            if _session_requires_deactivation(session):
                status = get_status()
                if status is PenguStatus.UNKNOWN:
                    log.error('Cannot recover stale Pengu session because status is unknown.')
                    return False
                if status is PenguStatus.ACTIVE:
                    if adopt_active and _is_league_running():
                        log.info(
                            'Adopting active stale Pengu session because League is still running.'
                        )
                        return True
                    if not deactivate():
                        log.error('Failed to recover stale Pengu session; keeping state.')
                        return False
            _clear_session()
            if legacy:
                _clear_active_flag()
            return True
        log.info('Detected legacy Pengu active flag; running migration deactivation.')
        if adopt_active:
            status = get_status()
            if status is PenguStatus.UNKNOWN:
                log.error('Cannot recover legacy Pengu session because status is unknown.')
                return False
            if status is PenguStatus.ACTIVE and _is_league_running():
                log.info(
                    'Adopting active legacy Pengu session because League is still running.'
                )
                return True
        if not deactivate():
            log.error('Legacy Pengu session recovery failed; keeping the active flag.')
            return False
        _clear_active_flag()
        return True


def cleanup_if_dirty() -> bool:
    return recover_stale_session(adopt_active=True)


_IFEO_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\LeagueClientUx.exe"


def _registered_pengu_core() -> Optional[Path]:
    if not _is_windows():
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _IFEO_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            debugger, _ = winreg.QueryValueEx(key, "Debugger")
        match = re.fullmatch(r'rundll32(?:\.exe)?\s+"([^"]+)",\s*#6000\s*', debugger, re.IGNORECASE)
        if not match:
            return None
        core = Path(match.group(1))
        if core.name.lower() == 'core.dll' and core.is_file():
            return core
    except (OSError, TypeError, ValueError):
        pass
    return None


def _is_bundled_copy(core: Path) -> bool:
    bundled = _get_bundled_pengu_dir()
    return bundled is not None and core.parent.resolve() == bundled.resolve()


def _hook_of_another_loader() -> Optional[Path]:
    core = _registered_pengu_core()
    if core is None or core.parent.resolve() == PENGU_DIR.resolve() or _is_bundled_copy(core):
        return None
    return core


def _remove_hook(core: Path) -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _IFEO_KEY, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as key:
            winreg.DeleteValue(key, "Debugger")
    except FileNotFoundError:
        return True
    except OSError as exc:
        log.error('Could not remove the Pengu hook left on %s: %s', core, exc)
        return False
    log.info('Removed the Pengu hook left on the bundled loader: %s', core)
    return True


def _is_dalia_loader(core: Path) -> bool:
    try:
        return 'Rose Loader'.encode('utf-16-le') in core.read_bytes()
    except OSError:
        return False


def _external_pengu_with_dalia_plugins() -> Optional[Path]:
    core = _hook_of_another_loader()
    if core is None or _is_dalia_loader(core):
        return None
    external = core.parent
    if ((external / 'Pengu Loader.exe').is_file()
            and (external / 'plugins' / 'DALIA-SkinMonitor' / 'index.js').is_file()
            and (external / 'plugins' / 'DALIA-UI' / 'index.js').is_file()):
        return external
    return None


def ensure_active_for_client() -> None:
    with _operation_lock:
        if _external_pengu_with_dalia_plugins() is not None:
            return
        core = _registered_pengu_core()
        if core is not None and core.parent.resolve() == PENGU_DIR.resolve():
            return
        if not _is_available() or get_status() is not PenguStatus.INACTIVE:
            return
        if _process_running((PENGU_EXE.name,)):
            log.info('No active Pengu Loader, but its window is open; Dalia enables its loader at the next client start.')
            return
        from config import get_config_option
        log.info('No active Pengu Loader; enabling the loader bundled with Dalia.')
        activate_on_start(get_config_option('General', 'clientPath'))


def is_client_restart_pending(pid: int) -> bool:
    return pid in _restart_pending


def retry_deferred_restart() -> None:
    if not _restart_pending:
        return

    def restart() -> None:
        global _restart_pending
        with _operation_lock:
            if not _restart_pending:
                return
            if _restart_pending & _process_ids(('LeagueClientUx.exe',)):
                if restart_client():
                    _restart_pending = frozenset()
            else:
                _restart_pending = frozenset()

    threading.Thread(target=restart, name='PenguClientRestart', daemon=True).start()


def activate_on_start(league_path: Optional[str] = None) -> bool:
    global _restart_pending
    with _operation_lock:
        external = _external_pengu_with_dalia_plugins()
        if external is not None:
            log.info('Using existing external Pengu Loader with Dalia plugins: %s', external)
            return _write_session(was_active=True, dalia_activated=False)
        if not _is_available():
            log.error('Pengu Loader executable is unavailable: %s', PENGU_EXE)
            return False

        stale_dalia_owned = False
        if _SESSION_FILE.exists() or _ACTIVE_FLAG.exists():
            session = _read_session()
            stale_dalia_owned = (
                _session_requires_deactivation(session)
                if session is not None
                else _ACTIVE_FLAG.exists()
            )
            if not recover_stale_session(adopt_active=True):
                return False

        initial = get_status()
        if initial is PenguStatus.UNKNOWN:
            log.error('Cannot start Dalia Pengu integration because initial status is unknown.')
            return False
        if league_path and not set_league_path(league_path):
            log.warning(
                'Could not configure League path: executable=%s league_path=%r',
                PENGU_EXE, league_path,
            )

        restart_needed = _process_running(('LeagueClientUx.exe',))
        activated_now = False
        if initial is PenguStatus.INACTIVE:
            log.info('Activating Pengu through official CLI (restart League: %s).', restart_needed)
            if not activate():
                return False
            activated_now = True
        elif stale_dalia_owned:
            log.info('Adopted the active Pengu session from the previous Dalia process (restart League: %s).',
                     restart_needed)
        else:
            log.info("Dalia's Pengu Loader was already active; adopting it (restart League: %s).", restart_needed)
        _ensure_loader_config()

        if not _write_session(was_active=False, dalia_activated=True):
            if activated_now:
                log.error('Could not persist session state; reverting activation.')
                deactivate()
            return False
        if _ACTIVE_FLAG.exists():
            _clear_active_flag()
        if restart_needed:
            _restart_pending = (frozenset() if restart_client()
                                else _process_ids(('LeagueClientUx.exe',)))
            if _restart_pending:
                log.info('Dalia Loader enabled; client restart deferred until the client is ready.')
        return True


def restore_after_dalia() -> bool:
    with _operation_lock:
        session = _read_session()
        legacy = _ACTIVE_FLAG.exists()
        if session is None and not legacy:
            return True
        should_deactivate = (
            _session_requires_deactivation(session) if session is not None else True
        )
        other = _hook_of_another_loader() if should_deactivate else None
        if other is not None:
            log.info('The Pengu hook runs another loader (%s); leaving it on.', other)
            should_deactivate = False
        if should_deactivate:
            restart_needed = _is_league_running()
            if not _is_available():
                log.error('Cannot restore Pengu state; executable is unavailable: %s', PENGU_EXE)
                return False
            log.info('Deactivating Pengu through official CLI.')
            if not deactivate():
                log.error('Pengu deactivation failed; keeping recovery state.')
                return False
            if restart_needed and not restart_client():
                log.warning(
                    'Pengu was deactivated, but League could not be restarted automatically. '
                    'Please close and reopen the League client to unload the plugins.'
                )
        _clear_session()
        if legacy:
            _clear_active_flag()
        return True


def deactivate_on_exit() -> bool:
    return restore_after_dalia()
