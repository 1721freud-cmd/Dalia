
from __future__ import annotations

import logging
import sys
import threading
import time
from contextlib import contextmanager
from typing import Iterator

from utils.core.logging import get_logger, get_named_logger
from utils.system.win32_base import (
    WM_CLOSE,
    SW_SHOWNORMAL,
    user32,
)

from ..ui.update_dialog import UpdateDialog
from ..sequences.skin_sync_sequence import SkinSyncSequence
from ..sequences.game_index_sequence import GameIndexSequence

log = get_logger()
updater_log = get_named_logger("updater", prefix="log_updater")


@contextmanager
def _route_logger(source: logging.Logger, target: logging.Logger) -> Iterator[None]:
    """Temporarily write *source* records through *target*'s handlers."""
    added = [handler for handler in target.handlers if handler not in source.handlers]
    previous_level = source.level
    for handler in added:
        source.addHandler(handler)
    # Only open the level up to DEBUG; a logger already at TRACE (debug log mode) must keep TRACE records
    if source.getEffectiveLevel() > logging.DEBUG:
        source.setLevel(logging.DEBUG)
    try:
        yield
    finally:
        for handler in added:
            source.removeHandler(handler)
        source.setLevel(previous_level)

MB_ICONERROR = 0x00000010
MB_OK = 0x00000000
MB_TOPMOST = 0x00040000


def _show_error(message: str) -> None:
    """Show error dialog to user"""
    try:
        user32.MessageBoxW(
            None,
            message,
            "Dalia - Launcher",
            MB_OK | MB_ICONERROR | MB_TOPMOST,
        )
        updater_log.error(f"Error dialog shown to user: {message}")
    except Exception:
        print(f"[Launcher] ERROR: {message}")
        updater_log.exception("Failed to show error dialog", exc_info=True)


def run_launcher(test_download_fail: bool = False, sync_skins: bool = True) -> None:
    """Display the Win32 update dialog and perform startup checks.

    Args:
        test_download_fail: If True, force skin download to fail (for testing)
        sync_skins: False skips the skin library check (--no-download-skins)
    """
    if sys.platform != "win32":
        log.debug("Win32 launcher skipped on non-Windows platform.")
        return

    from main.core.lockfile import update_instance_lock

    with update_instance_lock() as acquired:
        if not acquired:
            return
        with _route_logger(log, updater_log):
            _run_launcher_dialog(test_download_fail, holds_instance_lock=True, sync_skins=sync_skins)


def _run_launcher_dialog(test_download_fail: bool, *, holds_instance_lock: bool = False,
                         sync_skins: bool = True) -> None:
    updater_log.info("Launcher sequence starting.")
    dialog = UpdateDialog()
    try:
        dialog.show_window(SW_SHOWNORMAL)
        dialog.pump_messages()
        updater_log.info("Update dialog displayed.")

        result: dict[str, Exception] = {}
        done_event = threading.Event()

        def worker():
            try:
                if sync_skins:
                    skin_sequence = SkinSyncSequence()
                    skin_sequence.perform_skin_sync(dialog, test_fail=test_download_fail)
                else:
                    updater_log.info("Skin library check skipped (--no-download-skins).")

                GameIndexSequence().perform(dialog)

                dialog.set_detail("All checks complete.")
                dialog.set_status("Launching Dalia…")
                dialog.set_progress(100)
                dialog.pump_messages()
                time.sleep(0.4)
                updater_log.info("Launcher sequence completed successfully.")
            except SystemExit:
                updater_log.info("Launcher sequence exiting due to SystemExit.")
                raise
            except Exception as exc:  # noqa: BLE001
                result["error"] = exc
                log.error(f"Launcher error: {exc}", exc_info=True)
                _show_error(f"Failed to prepare Dalia:\n\n{exc}")
                updater_log.exception("Launcher sequence crashed", exc_info=True)
            finally:
                dialog.allow_close()
                if dialog.hwnd:
                    user32.PostMessageW(dialog.hwnd, WM_CLOSE, 0, 0)
                done_event.set()

        worker_thread = threading.Thread(target=worker, name="LauncherWorker", daemon=True)
        worker_thread.start()

        while not done_event.is_set():
            if not dialog.pump_messages(block=True):
                break

        worker_thread.join()

        if "error" in result:
            raise result["error"]
    finally:
        dialog.destroy_window()
        updater_log.info("Update dialog resources released.")
