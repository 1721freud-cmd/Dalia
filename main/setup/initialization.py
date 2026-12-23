import logging
import time
from typing import Optional

import argparse

from config import TRAY_INIT_SLEEP_S
from utils.core.logging import setup_logging, get_logger, install_uncaught_exception_logging, log_section, log_success
from utils.core.paths import get_user_data_dir, get_detected_user_info
from utils.integration.tray_manager import TrayManager

log = get_logger()


def setup_logging_and_cleanup(args: argparse.Namespace) -> None:
    from utils.core.logging import cleanup_logs
    cleanup_logs()
    
    if args.debug:
        log_mode = 'debug'
    elif args.verbose:
        log_mode = 'verbose'
    else:
        log_mode = 'customer'
    
    force_logs = bool(getattr(args, "logs", False))
    write_logs = (not bool(getattr(args, "dev", False))) or force_logs
    setup_logging(log_mode, write_logs=write_logs)
    install_uncaught_exception_logging()

    from utils.core.issue_reporter import start_session
    start_session()

    current_user, target_user, is_mismatch = get_detected_user_info()
    data_dir = get_user_data_dir()
    if is_mismatch:
        log.info(f"User mismatch detected: Running as '{current_user}', using '{target_user}' data directory")
        log.info(f"Data directory: {data_dir}")
    else:
        log.debug(f"User: {current_user}, Data directory: {data_dir}")

    logging.getLogger("PIL").setLevel(logging.INFO)

    if log_mode == 'customer':
        pass
    else:
        log_section(log, "Dalia Starting", "", {
            "Verbose Mode": "Enabled" if args.verbose else "Disabled",
            "Download Skins": "Enabled" if args.download_skins else "Disabled"
        })


def convert_stored_mods(tray_manager: Optional[TrayManager]) -> None:
    from injection.mods.conversion import convert_folder_mods

    def progress(index: int, total: int, name: str) -> None:
        if tray_manager:
            tray_manager.set_title(f"Dalia - preparing mods ({index}/{total}): {name}"[:127])

    try:
        converted = convert_folder_mods(progress=progress)
        if converted:
            log_success(log, f"Packed {converted} stored mod(s) into archives", "")
    except Exception as e:
        log.warning(f"[MODS] Could not convert the mods stored as folders: {e}")
    finally:
        if tray_manager:
            tray_manager.set_title("Dalia")


def initialize_tray_manager(args: argparse.Namespace) -> Optional[TrayManager]:
    try:
        tray_manager = TrayManager()
        tray_manager.start()
        log_success(log, "System tray icon initialized - console hidden", "")
        
        time.sleep(TRAY_INIT_SLEEP_S)
        
        
        return tray_manager
    except Exception as e:
        log.warning(f"Failed to initialize system tray: {e}")
        log.info("Application will continue without system tray icon")
        return None
