import ctypes
import sys
from typing import Optional, Tuple

from lcu import LCU, LCUSkinScraper
from state import SharedState, AppStatus
from injection import InjectionManager
from injection.game.game_monitor import resume_orphaned_game
from injection.mods.storage import ModStorageService
from utils.core.logging import get_log_file, get_logger, log_success
from utils.system.admin_utils import ensure_admin_rights
from utils.threading.thread_manager import create_daemon_thread
from config import APP_VERSION, set_config_option

log = get_logger()


def initialize_core_components(args, injection_threshold: Optional[float] = None) -> Tuple[LCU, LCUSkinScraper, SharedState, InjectionManager]:
    set_config_option("General", "installed_version", APP_VERSION)
    
    ensure_admin_rights()

    try:
        ModStorageService()
    except Exception as exc:
        log.warning("Failed to initialize mods storage directories: %s", exc)
    
    try:
        log.info("Initializing LCU client...")
        lcu = LCU(args.lockfile)
        log.info("LCU client initialized")

        log.info("Initializing skin scraper...")
        skin_scraper = LCUSkinScraper(lcu)
        log.info("Skin scraper initialized")
        
        log.info("Initializing shared state...")
        state = SharedState()
        log.info("Shared state initialized")
    except Exception as e:
        log.error("=" * 80)
        log.error("FATAL ERROR DURING INITIALIZATION")
        log.error("=" * 80)
        log.error(f"Failed to initialize core components: {e}")
        log.error(f"Error type: {type(e).__name__}")
        import traceback
        log.error(f"Traceback:\n{traceback.format_exc()}")
        log.error("=" * 80)
        
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"Dalia failed to initialize:\n\n{str(e)}\n\nCheck the log file for details:\n{get_log_file() or 'N/A'}",
                    "Dalia - Initialization Error",
                    0x50010
                )
            except Exception:
                pass
        sys.exit(1)
    
    try:
        log.info("Initializing injection manager...")
        injection_manager = InjectionManager(shared_state=state)
        create_daemon_thread(resume_orphaned_game, "OrphanedGameCheck").start()
        if injection_threshold is not None:
            from config import clamp_injection_threshold
            injection_threshold = clamp_injection_threshold(injection_threshold)
            log.info(f"Launcher override: setting injection threshold to {injection_threshold:.2f}s")
            injection_manager.injection_threshold = injection_threshold
        log.info("Injection manager initialized")
    except Exception as e:
        log.error("=" * 80)
        log.error("FATAL ERROR DURING INJECTION MANAGER INITIALIZATION")
        log.error("=" * 80)
        log.error(f"Failed to initialize injection manager: {e}")
        log.error(f"Error type: {type(e).__name__}")
        import traceback
        log.error(f"Traceback:\n{traceback.format_exc()}")
        log.error("=" * 80)
        
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"Dalia failed to initialize injection system:\n\n{str(e)}\n\nCheck the log file for details:\n{get_log_file() or 'N/A'}",
                    "Dalia - Injection Error",
                    0x50010
                )
            except Exception:
                pass
        sys.exit(1)
    
    return lcu, skin_scraper, state, injection_manager
