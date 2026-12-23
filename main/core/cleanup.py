import sys

import utils.integration.pengu_loader as pengu_loader
from utils.core.logging import exit_now, get_logger, log_section, log_success
from utils.threading.thread_manager import ThreadManager
from utils.integration.tray_manager import TrayManager
from state import SharedState
from config import THREAD_JOIN_TIMEOUT_S, THREAD_FORCE_EXIT_TIMEOUT_S
from .lockfile import cleanup_lock_file
from .state import get_app_state
from main.setup.console import cleanup_console

log = get_logger()


def perform_cleanup(state: SharedState, thread_manager: ThreadManager, tray_manager: TrayManager, injection_manager=None) -> None:
    get_app_state().shutting_down = True
    log_section(log, "Cleanup", "")

    try:
        from injection.game.game_monitor import resume_orphaned_game
        resume_orphaned_game()
    except Exception as e:
        log.warning(f"Error resuming a held game during cleanup: {e}")

    try:
        pengu_loader.deactivate_on_exit()
    except Exception as e:
        log.warning(f"Error deactivating Pengu Loader during cleanup: {e}")

    if injection_manager:
        try:
            log.info("Restoring the game's files...")
            injection_manager.shutdown()
            log_success(log, "Injection backend released", "")
        except Exception as e:
            log.warning(f"Error restoring the game's files: {e}")
    
    if tray_manager:
        try:
            log.info("Stopping system tray...")
            tray_manager.stop()
            log_success(log, "System tray stopped", "✓")
        except Exception as e:
            log.warning(f"Error stopping system tray: {e}")
    
    still_alive, elapsed = thread_manager.stop_all(timeout=THREAD_JOIN_TIMEOUT_S)
    
    if still_alive:
        log.warning(f"Some threads did not stop: {', '.join(still_alive)}")
        log.warning(f"Cleanup took {elapsed:.1f}s - forcing exit")
        
        cleanup_lock_file()
        
        if elapsed > THREAD_FORCE_EXIT_TIMEOUT_S:
            log.error(f"Forced exit after {elapsed:.1f}s - threads still running")
            exit_now(0)
    else:
        log_success(log, f"All threads stopped cleanly in {elapsed:.1f}s", "")
    
    cleanup_lock_file()
    
    cleanup_console()
