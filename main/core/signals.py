import signal
import sys

import utils.integration.pengu_loader as pengu_loader
from utils.core.logging import exit_now, get_logger

from .state import get_app_state

log = get_logger()


def signal_handler(signum, frame):
    app_state = get_app_state()
    if app_state.shutting_down:
        return
    app_state.shutting_down = True
    
    print(f"\nReceived signal {signum}, initiating graceful shutdown...")
    try:
        pengu_loader.deactivate_on_exit()
    except Exception:
        log.warning("Failed to deactivate Pengu Loader during shutdown", exc_info=True)
    raise KeyboardInterrupt


def force_quit_handler():
    app_state = get_app_state()
    if app_state.shutting_down:
        return
    app_state.shutting_down = True
    
    print("\nForce quit initiated...")
    try:
        pengu_loader.deactivate_on_exit()
    except Exception:
        log.warning("Failed to deactivate Pengu Loader during shutdown", exc_info=True)
    exit_now(0)


def _start_shutdown_watcher() -> None:
    import ctypes
    from ctypes import wintypes
    import threading

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    WM_QUERYENDSESSION = 0x0011
    WM_ENDSESSION = 0x0016

    pointer_size = ctypes.sizeof(ctypes.c_void_p)
    LRESULT = (
        getattr(wintypes, "LRESULT", None)
        or (ctypes.c_longlong if pointer_size == 8 else ctypes.c_long)
    )
    WPARAM = getattr(wintypes, "WPARAM", ctypes.c_ulonglong if pointer_size == 8 else ctypes.c_ulong)
    LPARAM = getattr(wintypes, "LPARAM", ctypes.c_longlong if pointer_size == 8 else ctypes.c_long)

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

    HCURSOR = getattr(wintypes, "HCURSOR", wintypes.HANDLE)
    HICON = getattr(wintypes, "HICON", wintypes.HANDLE)
    HBRUSH = getattr(wintypes, "HBRUSH", wintypes.HANDLE)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", HICON),
            ("hCursor", HCURSOR),
            ("hbrBackground", HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", HICON),
        ]

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
    user32.DefWindowProcW.restype = LRESULT

    @WNDPROC
    def _wnd_proc(hwnd, msg, wparam, lparam):
        if msg == WM_QUERYENDSESSION:
            return 1
        if msg == WM_ENDSESSION:
            if wparam:
                app_state = get_app_state()
                if not app_state.shutting_down:
                    app_state.shutting_down = True
                    try:
                        pengu_loader.deactivate_on_exit()
                    except Exception:
                        log.warning("Failed to deactivate Pengu Loader on session end", exc_info=True)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    _start_shutdown_watcher._prevent_gc = _wnd_proc

    def _run() -> None:
        class_name = "DaliaShutdownWatcher"
        h_instance = kernel32.GetModuleHandleW(None)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = _wnd_proc
        wc.hInstance = h_instance
        wc.lpszClassName = class_name

        if not user32.RegisterClassExW(ctypes.byref(wc)):
            return

        hwnd = user32.CreateWindowExW(
            0,
            class_name,
            "Dalia Shutdown Watcher",
            0,
            0, 0, 0, 0,
            None,
            None,
            h_instance,
            None,
        )
        if not hwnd:
            return

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    t = threading.Thread(target=_run, name="ShutdownWatcher", daemon=True)
    t.start()


def setup_signal_handlers() -> None:
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    if sys.platform == "win32":
        _start_shutdown_watcher()
