import atexit
import ctypes
import os
import sys
import time
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path

from utils.core.logging import get_logger
from utils.core.paths import get_state_dir
from config import SINGLE_INSTANCE_MUTEX_NAME, LOCK_FILE_NAME

from .state import get_app_state

log = get_logger()

ERROR_ALREADY_EXISTS = 183

if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL


class LockFile:
    def __init__(self, lock_path: Path):
        self.path = lock_path
        self.file_handle = None
        self._acquired = False
        
    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            self.file_handle = open(self.path, 'x')
            self.file_handle.write(f"{os.getpid()}\n")
            self.file_handle.write(f"{time.time()}\n")
            self.file_handle.flush()
            self._acquired = True
            app_state = get_app_state()
            app_state.lock_file = self.file_handle
            app_state.lock_file_path = self.path
            return self
        except FileExistsError:
            if self._is_stale_lock():
                self.path.unlink()
                return self.__enter__()
            raise RuntimeError("Another instance is already running")
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if self.file_handle:
                self.file_handle.close()
            if self.path.exists():
                self.path.unlink()
        except (IOError, OSError, PermissionError) as e:
            log.debug(f"Lock file cleanup error (non-critical): {e}")
        return False
    
    def _is_stale_lock(self) -> bool:
        try:
            with open(self.path, 'r') as f:
                lines = f.readlines()
                if len(lines) >= 1:
                    old_pid = int(lines[0].strip())
                    try:
                        import psutil
                        return not psutil.pid_exists(old_pid)
                    except ImportError:
                        try:
                            ctypes.windll.kernel32.OpenProcess(0x1000, False, old_pid)
                            return False
                        except OSError:
                            return True
        except (IOError, ValueError):
            return True
        return False


def create_lock_file() -> bool:
    try:
        state_dir = get_state_dir()
        state_dir.mkdir(parents=True, exist_ok=True)
        
        lock_file_path = state_dir / "rose.lock"
        app_state = get_app_state()
        app_state.lock_file_path = lock_file_path
        
        try:
            app_state.lock_file = open(lock_file_path, 'x')
            app_state.lock_file.write(f"{os.getpid()}\n")
            app_state.lock_file.write(f"{time.time()}\n")
            app_state.lock_file.flush()
            
            atexit.register(cleanup_lock_file)
            
            return True
        except FileExistsError:
            try:
                with open(lock_file_path, 'r') as f:
                    lines = f.readlines()
                    if len(lines) >= 1:
                        old_pid = int(lines[0].strip())
                        try:
                            import psutil
                            if psutil.pid_exists(old_pid):
                                return False
                        except ImportError:
                            try:
                                ctypes.windll.kernel32.OpenProcess(0x1000, False, old_pid)
                                return False
                            except OSError:
                                log.debug(f"Old process {old_pid} no longer exists")
                    
                    os.remove(lock_file_path)
                    
                    app_state.lock_file = open(lock_file_path, 'x')
                    app_state.lock_file.write(f"{os.getpid()}\n")
                    app_state.lock_file.write(f"{time.time()}\n")
                    app_state.lock_file.flush()
                    atexit.register(cleanup_lock_file)
                    return True
                    
            except (IOError, ValueError) as e:
                log.debug(f"Lock file read error: {e}, assuming stale")
                try:
                    os.remove(lock_file_path)
                    app_state.lock_file = open(lock_file_path, 'x')
                    app_state.lock_file.write(f"{os.getpid()}\n")
                    app_state.lock_file.write(f"{time.time()}\n")
                    app_state.lock_file.flush()
                    atexit.register(cleanup_lock_file)
                    return True
                except (IOError, OSError) as cleanup_error:
                    log.error(f"Failed to create lock file after cleanup: {cleanup_error}")
                    return False
                
    except (IOError, OSError, PermissionError) as e:
        log.error(f"Failed to create lock file: {e}")
        return False


def create_single_instance_mutex() -> bool:
    if sys.platform != "win32":
        return True

    app_state = get_app_state()
    if app_state.mutex_handle:
        return True

    try:
        handle = _kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX_NAME)
        if not handle:
            log.error("CreateMutexW failed: %s", ctypes.WinError(ctypes.get_last_error()))
            return False

        last_error = ctypes.get_last_error()
        if last_error == ERROR_ALREADY_EXISTS:
            _kernel32.CloseHandle(handle)
            return False

        app_state.mutex_handle = handle

        try:
            stale_lock_path = get_state_dir() / LOCK_FILE_NAME
            if stale_lock_path.exists():
                stale_lock_path.unlink()
        except Exception as e:
            log.debug("Could not remove legacy lock file: %s", e)

        atexit.register(cleanup_lock_file)
        return True
    except Exception as e:
        log.error(f"Failed to create mutex: {e}")
        return False


@contextmanager
def update_instance_lock():
    if sys.platform != "win32":
        yield False
        return
    already_held = bool(get_app_state().mutex_handle)
    acquired = create_single_instance_mutex()
    try:
        yield acquired
    finally:
        if acquired and not already_held:
            cleanup_lock_file()


def cleanup_lock_file() -> None:
    try:
        app_state = get_app_state()

        if sys.platform == "win32" and app_state.mutex_handle:
            try:
                _kernel32.CloseHandle(app_state.mutex_handle)
            except Exception as e:
                log.debug("Could not close single-instance mutex handle: %s", e)
            app_state.mutex_handle = None

        if app_state.lock_file:
            app_state.lock_file.close()
            app_state.lock_file = None

        if app_state.lock_file_path and app_state.lock_file_path.exists():
            app_state.lock_file_path.unlink()
    except (IOError, OSError, PermissionError) as e:
        log.debug(f"Lock file cleanup error (non-critical): {e}")


def check_single_instance() -> None:
    if sys.platform == "win32":
        if not create_single_instance_mutex():
            try:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    "Dalia (or another version of it) is already running!\n\nPlease close the existing instance before starting a new one.",
                    "Dalia - Instance Already Running",
                    0x50010,
                )
            except Exception:
                log.error("Dalia (or another version of it) is already running!")
            sys.exit(1)
        return

    if not create_lock_file():
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.MessageBoxW(
                    0, 
                    "Dalia (or another version of it) is already running!\n\nPlease close the existing instance before starting a new one.",
                    "Dalia - Instance Already Running",
                    0x50010
                )
            except (OSError, AttributeError) as e:
                log.error(f"Failed to show message box: {e}")
                log.error("Dalia (or another version of it) is already running!")
                log.error("Please close the existing instance before starting a new one.")
        else:
            log.error("Dalia (or another version of it) is already running!")
            log.error("Please close the existing instance before starting a new one.")
        sys.exit(1)
