import argparse
import sys
from typing import Optional
from pathlib import Path

MIN_PYTHON = (3, 11)
if sys.version_info < MIN_PYTHON:
    raise RuntimeError(
        f"Dalia requires Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer. "
        "Please upgrade your interpreter and rebuild the application."
    )


from .setup.console import setup_console, redirect_none_streams, start_console_buffer_manager
setup_console()
redirect_none_streams()
start_console_buffer_manager()

from .core.signals import setup_signal_handlers
setup_signal_handlers()

from .setup.arguments import setup_arguments
from .setup.initialization import convert_stored_mods, setup_logging_and_cleanup, initialize_tray_manager
from .core.lockfile import check_single_instance
from .core.initialization import initialize_core_components
from .core.threads import initialize_threads
from .core.lcu_handler import create_lcu_disconnection_handler
from .core.cleanup import perform_cleanup
from .runtime.loop import run_main_loop

import utils.integration.pengu_loader as pengu_loader
from state import AppStatus
from utils.core.logging import get_logger, log_success
from utils.core.issue_reporter import report_issue
from utils.threading.thread_manager import ThreadManager, create_daemon_thread
from config import MAIN_LOOP_FORCE_QUIT_TIMEOUT_S, get_config_option, set_config_option
from injection.config.config_manager import ConfigManager
from injection.game.game_detector import GameDetector
from injection.mods.mod_facts import remove_unpacked_leftovers
import time

log = get_logger()


def _warn_pengu_activation_failed() -> None:
    log = get_logger()
    log.error("[Pengu] Activation failed - Dalia will not appear in the League client")
    report_issue(
        "PENGU_ACTIVATION_FAILED",
        "error",
        "Pengu Loader could not be activated, so Dalia did not appear in the League client.",
        hint="Close the League client, then restart Dalia. If it happens again, make sure your antivirus is not blocking Pengu Loader.",
    )
    if sys.platform != "win32":
        return

    def show():
        import ctypes
        try:
            ctypes.windll.user32.MessageBoxW(
                0,
                "Dalia could not activate Pengu Loader, so it will not appear in the League client.\n\n"
                "Close the League client, then restart Dalia.\n"
                "If it happens again, make sure your antivirus is not blocking Pengu Loader.\n\n"
                "Details are in %LOCALAPPDATA%\\Rose\\logs\\",
                "Dalia - Pengu Loader",
                0x50030,
            )
        except Exception as e:
            log.warning(f"[Pengu] Could not show the activation warning: {e}")

    create_daemon_thread(show, "PenguActivationWarning").start()


def _warn_pengu_injection_failed(client_pid: int) -> None:
    log = get_logger()
    report_issue(
        "PENGU_INJECTION_FAILED",
        "error",
        "Pengu Loader was not loaded into the League client, so Dalia did not appear in it.",
        details={"client_pid": client_pid},
        hint="Right-click Dalia in the system tray and choose Diagnose Dalia startup.",
    )
    if sys.platform != "win32":
        return

    import ctypes
    try:
        ctypes.windll.user32.MessageBoxW(
            0,
            "Dalia did not load into this League client: Pengu Loader's DLL is missing from it.\n\n"
            "Right-click Dalia's system tray icon and choose Diagnose Dalia startup. "
            "Keep League open while collecting the report.\n\n"
            "The report (report.txt) names the problem and how to fix it.",
            "Dalia - Client injection failed",
            0x50030,
        )
    except Exception as e:
        log.warning(f"[Pengu] Could not show the injection warning: {e}")


def _setup_pengu_and_injection(lcu, injection_manager, activate_pengu: bool = True) -> None:
    log.info("Detecting League paths...")

    config_manager = ConfigManager()
    game_detector = GameDetector(config_manager)
    league_path, client_path = game_detector.detect_paths()

    if not league_path or not client_path:
        log.warning("Could not detect League paths, skipping setup")
        return

    log.info("Saving League paths to config.ini: league=%s, client=%s", league_path, client_path)
    config_manager.save_paths(str(league_path), str(client_path))

    max_verify_attempts = 5
    verify_interval = 0.2
    paths_verified = False

    for attempt in range(max_verify_attempts):
        saved_league_path = config_manager.load_league_path()
        saved_client_path = config_manager.load_client_path()

        if saved_league_path and saved_client_path:
            saved_league_normalized = str(Path(saved_league_path).resolve())
            saved_client_normalized = str(Path(saved_client_path).resolve())
            league_normalized = str(league_path.resolve())
            client_normalized = str(client_path.resolve())

            if saved_league_normalized == league_normalized and saved_client_normalized == client_normalized:
                paths_verified = True
                log.info("Paths verified in config.ini")
                break

        if attempt < max_verify_attempts - 1:
            time.sleep(verify_interval)

    if not paths_verified:
        log.warning("Could not verify paths in config.ini, continuing anyway")

    if activate_pengu:
        log.info("Setting client path in Pengu Loader and activating...")
        if not pengu_loader.activate_on_start(str(client_path)):
            _warn_pengu_activation_failed()

    log.info("Initializing injection system...")
    injection_manager.initialize_when_ready()


def _schedule_restart() -> bool:
    import os
    import subprocess
    import tempfile

    try:
        pid = os.getpid()
        if getattr(sys, 'frozen', False):
            exe_path = Path(sys.executable).resolve()
            workdir = exe_path.parent
            launch_cmd = f'start "" /D "{workdir}" "{exe_path}"'
        else:
            exe_path = Path(sys.executable).resolve()
            workdir = Path(__file__).parent.parent
            launch_cmd = f'start "" /D "{workdir}" "{exe_path}" "main.py"'

        batch_path = Path(tempfile.gettempdir()) / f"dalia_restart_{pid}.bat"

        batch_content = (
            "@echo off\n"
            "setlocal enableextensions\n"
            f'set "TARGET_PID={pid}"\n'
            ":wait\n"
            'tasklist /FI "PID eq %TARGET_PID%" /NH 2>NUL | find /I "%TARGET_PID%" >NUL\n'
            'if not errorlevel 1 (\n'
            '    ping 127.0.0.1 -n 2 >NUL\n'
            '    goto wait\n'
            ')\n'
            "set PYINSTALLER_RESET_ENVIRONMENT=1\n"
            f"{launch_cmd}\n"
            'del "%~f0" >NUL 2>&1\n'
            "exit\n"
        )
        batch_path.write_text(batch_content, encoding="utf-8")

        subprocess.Popen(
            ["cmd", "/c", str(batch_path)],
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        log.info(f"Restart scheduled via {batch_path}")
        return True
    except Exception as e:
        log.error(f"Failed to schedule restart: {e}")
        return False

def _restore_game_files_left_patched() -> None:
    try:
        from injection.core.backend import WadAlignBackend
        WadAlignBackend.recover_at_startup()
    except Exception as e:
        log.error(f"[BACKEND] Startup restore failed: {e}")


def _remove_unpacked_mods_while_alone() -> None:
    remove_unpacked_leftovers()


def run_league_unlock(args: Optional[argparse.Namespace] = None,
                      injection_threshold: Optional[float] = None) -> None:
    check_single_instance()
    _remove_unpacked_mods_while_alone()

    pengu_loader.cleanup_if_dirty()

    if args is None:
        args = setup_arguments()
    
    setup_logging_and_cleanup(args)

    _restore_game_files_left_patched()

    tray_manager = initialize_tray_manager(args)
    
    app_status = AppStatus(tray_manager)
    log_success(log, "App status manager initialized", "")
    
    app_status.update_status(force=True)

    convert_stored_mods(tray_manager)

    lcu, skin_scraper, state, injection_manager = initialize_core_components(args, injection_threshold)
    
    state.skin_write_ms = max(0, int(injection_manager.injection_threshold * 1000))
    state.inject_batch = getattr(args, 'inject_batch', state.inject_batch) or state.inject_batch
    
    on_lcu_disconnected = create_lcu_disconnection_handler(state, skin_scraper, app_status)

    def on_lcu_reconnected():
        log.info("[Main] LCU reconnected after account swap - keeping Pengu Loader active...")
        try:
            _setup_pengu_and_injection(lcu, injection_manager, activate_pengu=False)
        except Exception as e:
            log.warning(f"[Main] Failed to re-initialize after reconnection: {e}")

    if tray_manager:
        def updated_tray_quit_callback():
            log.info("Setting stop flag from tray quit")
            log.debug(f"[DEBUG] State before setting stop: {state.stop}")
            state.stop = True
            log.debug(f"[DEBUG] State after setting stop: {state.stop}")
            log.info("Stop flag set - main loop should exit")
            
            if sys.platform == "win32":
                try:
                    import msvcrt
                    if msvcrt.kbhit():
                        msvcrt.getch()
                except (ImportError, OSError) as e:
                    log.debug(f"Console input check failed: {e}")
            
            def force_quit_timeout():
                import time
                from .core.signals import force_quit_handler
                time.sleep(MAIN_LOOP_FORCE_QUIT_TIMEOUT_S)
                from .core.state import get_app_state
                app_state = get_app_state()
                if not app_state.shutting_down:
                    log.warning(f"Main loop did not exit within {MAIN_LOOP_FORCE_QUIT_TIMEOUT_S}s - forcing quit")
                    force_quit_handler()
            
            timeout_thread = create_daemon_thread(target=force_quit_timeout, 
                                                 name="ForceQuitTimeout")
            timeout_thread.start()
        
        tray_manager.quit_callback = updated_tray_quit_callback

        def updated_tray_restart_callback():
            log.info("Restart requested from tray - scheduling relaunch")
            if not _schedule_restart():
                log.warning("Restart scheduling failed; Dalia will quit without relaunching")
            state.stop = True
            log.info("Stop flag set - main loop should exit before relaunch")

            if sys.platform == "win32":
                try:
                    import msvcrt
                    if msvcrt.kbhit():
                        msvcrt.getch()
                except (ImportError, OSError) as e:
                    log.debug(f"Console input check failed: {e}")

            def force_quit_timeout():
                import time
                from .core.signals import force_quit_handler
                time.sleep(MAIN_LOOP_FORCE_QUIT_TIMEOUT_S)
                from .core.state import get_app_state
                app_state = get_app_state()
                if not app_state.shutting_down:
                    log.warning(f"Main loop did not exit within {MAIN_LOOP_FORCE_QUIT_TIMEOUT_S}s - forcing quit")
                    force_quit_handler()

            timeout_thread = create_daemon_thread(target=force_quit_timeout,
                                                 name="ForceQuitTimeout")
            timeout_thread.start()

        tray_manager.restart_callback = updated_tray_restart_callback

        tray_manager.run_pending_request()

    if state.stop:
        perform_cleanup(state, ThreadManager(), tray_manager, injection_manager)
        return
    
    thread_manager, t_phase, t_ui, t_ws, t_lcu_monitor = initialize_threads(
        lcu, state, args, injection_manager, skin_scraper, app_status, on_lcu_disconnected, on_lcu_reconnected
    )

    log.info("Activating Pengu Loader...")
    pengu_active = pengu_loader.activate_on_start(get_config_option("General", "clientPath"))
    if not pengu_active:
        log.warning("Pengu Loader could not be activated yet; retrying once the client is up")

    log.info("Waiting for WebSocket status to be active...")
    while not t_ws.connection.is_connected:
        time.sleep(0.1)

    log.info("WebSocket status is active, proceeding with Pengu Loader and injection system setup")

    pengu_loader.retry_deferred_restart()

    _setup_pengu_and_injection(lcu, injection_manager, activate_pengu=not pengu_active)

    from utils.integration.startup_verifier import StartupInjectionVerifier
    verifier = StartupInjectionVerifier(lcu, state, t_ui.websocket_server, _warn_pengu_injection_failed)
    thread_manager.register("Startup injection verifier", verifier, stop_method=verifier.stop)
    verifier.start()
    
    try:
        run_main_loop(state, skin_scraper)
    finally:
        perform_cleanup(state, thread_manager, tray_manager, injection_manager)


def main() -> None:
    args = setup_arguments()
    if sys.platform == "win32":
        check_single_instance()
        if not args.dev:
            try:
                from launcher import run_launcher
                run_launcher(
                    test_download_fail=getattr(args, 'test_download_fail', False),
                    sync_skins=getattr(args, 'download_skins', True),
                )
            except ModuleNotFoundError as err:
                print(f"[Launcher] Unable to import launcher module: {err}")
            except Exception as err:
                print(f"[Launcher] Launcher encountered an error: {err}")

    run_league_unlock(args=args)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        import ctypes
        try:
            from utils.core.issue_reporter import report_issue
            report_issue(
                "FATAL_CRASH",
                "error",
                "Dalia crashed unexpectedly.",
                details={"type": type(e).__name__, "error": str(e)},
                hint="Check %LOCALAPPDATA%\\Rose\\logs\\ for details.",
            )
        except Exception:
            pass
        
        error_msg = f"""
================================================================================
FATAL ERROR - Dalia Crashed
================================================================================
Error: {e}
Type: {type(e).__name__}

Traceback:
{traceback.format_exc()}
================================================================================

This error has been logged. Please report this issue with the log file.
Log location: Check %LOCALAPPDATA%\\Rose\\logs\\
================================================================================
"""
        
        try:
            log = get_logger()
            log.error(error_msg)
        except (AttributeError, RuntimeError, OSError) as e:
            print(error_msg, file=sys.stderr)
            print(f"Logging system error: {e}", file=sys.stderr)
        
        if sys.platform == "win32":
            try:
                ctypes.windll.user32.MessageBoxW(
                    0,
                    f"Dalia crashed with an unhandled error:\n\n{str(e)}\n\nError type: {type(e).__name__}\n\nPlease check the log file in:\n%LOCALAPPDATA%\\Rose\\logs\\",
                    "Dalia - Fatal Error",
                    0x50010
                )
            except Exception:
                pass
        
        sys.exit(1)
