import subprocess
import threading
from pathlib import Path
from typing import Optional, Callable
import pystray
from PIL import Image, ImageDraw
from utils.core.logging import get_logger
from utils.core.paths import get_user_data_dir, open_folder_in_explorer
from utils.core.startup_diagnostics import run_startup_diagnostics
from config import (
    APP_VERSION,
    TRAY_READY_MAX_WAIT_S, TRAY_READY_CHECK_INTERVAL_S,
    TRAY_THREAD_JOIN_TIMEOUT_S, TRAY_ICON_WIDTH, TRAY_ICON_HEIGHT,
    TRAY_ICON_ELLIPSE_COORDS, TRAY_ICON_BORDER_WIDTH,
    TRAY_ICON_FONT_SIZE, TRAY_ICON_TEXT_X, TRAY_ICON_TEXT_Y
)

log = get_logger()


class TrayManager:
    def __init__(self, quit_callback: Optional[Callable] = None, restart_callback: Optional[Callable] = None):
        self.quit_callback = quit_callback
        self.restart_callback = restart_callback
        self.icon = None
        self.tray_thread = None
        self._stop_event = threading.Event()
        self._pending_request = None
        self._pending_lock = threading.Lock()
        self._diagnostics_lock = threading.Lock()
        self._diagnostics_thread = None
        self._diagnostics_dialog = None
        self._locked_icon_image = None
        self._unlocked_icon_image = None
        self._base_icon_image = None
        
    def _create_icon_image(self) -> Image.Image:
        width, height = TRAY_ICON_WIDTH, TRAY_ICON_HEIGHT
        image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        
        draw.ellipse(TRAY_ICON_ELLIPSE_COORDS, fill=(0, 100, 200, 255), outline=(0, 50, 100, 255), width=TRAY_ICON_BORDER_WIDTH)
        
        try:
            from PIL import ImageFont
            font = ImageFont.truetype("arial.ttf", TRAY_ICON_FONT_SIZE)
        except (OSError, FileNotFoundError, ImportError) as e:
            log.debug(f"Could not load Arial font: {e}")
            font = ImageFont.load_default()
        except Exception as e:
            log.debug(f"Unexpected error loading font: {e}")
            font = ImageFont.load_default()
        
        draw.text((TRAY_ICON_TEXT_X, TRAY_ICON_TEXT_Y), "SC", fill=(255, 255, 255, 255), font=font)
        
        return image
    
    def _load_icon_from_file(self, icon_name: str) -> Optional[Image.Image]:
        try:
            from utils.core.paths import get_asset_path
            icon_path = get_asset_path(icon_name)
            
            if icon_path.exists():
                log.debug(f"Loading tray icon from: {icon_path}")
                with Image.open(icon_path) as img:
                    img = img.convert('RGBA')
                    img = img.resize((128, 128), Image.Resampling.LANCZOS)
                    return img.copy()
            else:
                log.warning(f"Icon '{icon_name}' not found at: {icon_path}")
        except Exception as e:
            log.error(f"Failed to load icon '{icon_name}': {e}")
        return None
    
    def _load_icons(self):
        self._locked_icon_image = self._load_icon_from_file("tray_starting.png")
        
        self._unlocked_icon_image = self._load_icon_from_file("tray_ready.png")
        
        if not self._locked_icon_image and not self._unlocked_icon_image:
            try:
                import sys
                if getattr(sys, 'frozen', False):
                    base_dir = Path(sys.executable).parent
                    possible_paths = [
                        base_dir / "icon.png",
                        base_dir / "_internal" / "icon.png",
                    ]
                else:
                    base_dir = Path(__file__).parent.parent
                    possible_paths = [base_dir / "icon.png"]
                
                for icon_path_png in possible_paths:
                    if icon_path_png.exists():
                        log.debug(f"Loading fallback icon from: {icon_path_png}")
                        with Image.open(icon_path_png) as img:
                            img = img.convert('RGBA')
                            img = img.resize((128, 128), Image.Resampling.LANCZOS)
                            self._locked_icon_image = img.copy()
                            self._unlocked_icon_image = img.copy()
                        break
            except Exception as e:
                log.warning(f"Failed to load fallback icon: {e}")
    
    def _get_icon_image(self) -> Image.Image:
        self._load_icons()
        
        if self._locked_icon_image:
            return self._locked_icon_image
        
        return self._create_icon_image()
    
    def _on_quit(self, icon, item):
        log.info("Quit requested from system tray")
        with self._pending_lock:
            if not self.quit_callback:
                log.info("Dalia is still starting - it quits once started")
                self._pending_request = lambda: self._on_quit(icon, item)
                return
        try:
            self._stop_event.set()
            
            if self.quit_callback:
                self.quit_callback()
        except SystemExit:
            log.info("System exit requested from quit callback")
        except Exception as e:
            log.error(f"Error in quit callback: {e}")
        finally:
            try:
                icon.stop()
                log.debug("Tray icon stopped from quit handler")
            except Exception as e:
                log.debug(f"Error stopping tray icon: {e}")
    
    def _on_icon_click(self, icon, item):
        pass
    
    def _on_repair_client(self, icon, item):
        log.info("Client repair requested from system tray")
        threading.Thread(target=self._repair_client, name="ClientRepair", daemon=True).start()

    def _repair_client(self):
        from utils.integration import pengu_loader

        try:
            repaired = pengu_loader.restart_client()
        except Exception as e:
            log.error(f"Failed to restart the client's interface: {e}")
            repaired = False
        if repaired:
            return
        try:
            if self.icon and not self._stop_event.is_set():
                self.icon.notify(
                    "Solo se puede con el cliente abierto, fuera de cola, selección de campeón y partida.",
                    "No se pudo reparar el cliente",
                )
        except Exception as e:
            log.debug(f"Could not show the client repair notification: {e}")

    def _on_open_mods(self, icon, item):
        log.info("Open Mods Folder requested from system tray")
        try:
            open_folder_in_explorer(get_user_data_dir() / "mods")
        except Exception as e:
            log.error(f"Failed to open mods folder: {e}")
            
    def _on_restart(self, icon, item):
        log.info("Restart requested from system tray")
        with self._pending_lock:
            if not self.restart_callback:
                log.info("Dalia is still starting - it restarts once started")
                self._pending_request = lambda: self._on_restart(icon, item)
                return
        try:
            self._stop_event.set()
            
            if self.restart_callback:
                self.restart_callback()
        except SystemExit:
            log.info("System exit requested from restart callback")
        except Exception as e:
            log.error(f"Error in restart callback: {e}")
        finally:
            try:
                icon.stop()
                log.debug("Tray icon stopped from restart handler")
            except Exception as e:
                log.debug(f"Error stopping tray icon: {e}")

    def run_pending_request(self):
        with self._pending_lock:
            request, self._pending_request = self._pending_request, None
        if request:
            request()

    def _refresh_diagnostics_menu(self):
        try:
            if self.icon and not self._stop_event.is_set():
                self.icon.update_menu()
        except Exception as e:
            log.debug(f"Could not refresh diagnostics menu: {e}")

    def _notify_diagnostics(self, message):
        try:
            if self.icon and not self._stop_event.is_set():
                self.icon.notify(message, "Dalia startup diagnostics")
        except Exception as e:
            log.debug(f"Could not show diagnostics notification: {e}")

    def _on_diagnose_startup(self, icon, item):
        if self._stop_event.is_set() or not self._diagnostics_lock.acquire(blocking=False):
            return
        try:
            self._refresh_diagnostics_menu()
            self._diagnostics_thread = threading.Thread(
                target=self._collect_startup_diagnostics, name="DaliaStartupDiagnostics", daemon=True,
            )
            self._diagnostics_thread.start()
        except Exception:
            self._diagnostics_lock.release()
            self._refresh_diagnostics_menu()
            log.exception("Could not start startup diagnostics")
            self._notify_diagnostics("Could not start diagnostics. Please retry.")

    def _collect_startup_diagnostics(self):
        try:
            try:
                from utils.integration.diagnostics_progress import DiagnosticsProgressDialog

                if self._diagnostics_dialog:
                    self._diagnostics_dialog.close()
                self._diagnostics_dialog = DiagnosticsProgressDialog()
                self._diagnostics_dialog.start()
            except Exception:
                log.exception("Could not open diagnostics progress window")
                self._notify_diagnostics("Diagnostics started. Checking Windows and Dalia; this can take up to 3 minutes.")
            result = run_startup_diagnostics(self._stop_event)
            log.info("Startup diagnostics: %s Reports: %s", result.message, result.directory)
            if result.cancelled or self._stop_event.is_set():
                return
            if self._diagnostics_dialog:
                self._diagnostics_dialog.finish(result.message, result.directory, result.completed)
            self._notify_diagnostics(result.message)
            try:
                open_folder_in_explorer(result.directory)
            except Exception as e:
                log.warning(f"Could not open diagnostics folder: {e}")
                self._notify_diagnostics("Reports saved. Use Open Logs folder in the tray menu.")
        except Exception:
            log.exception("Startup diagnostics failed")
            if self._diagnostics_dialog:
                self._diagnostics_dialog.finish("Could not save diagnostics. Check the Dalia logs and folder permissions.")
            self._notify_diagnostics("Could not save diagnostics. Check the Dalia logs and folder permissions.")
        finally:
            if self._stop_event.is_set() and self._diagnostics_dialog:
                self._diagnostics_dialog.close()
            self._diagnostics_lock.release()
            self._refresh_diagnostics_menu()

    def _on_open_pengu(self, icon, item):
        from utils.integration.pengu_loader import PENGU_DIR, PENGU_EXE
        try:
            subprocess.Popen([str(PENGU_EXE)], cwd=str(PENGU_DIR))
        except OSError as e:
            log.error(f"Failed to open Pengu Loader: {e}")

    def _on_open_logs(self, icon, item):
        try:
            open_folder_in_explorer(get_user_data_dir() / "logs")
        except Exception as e:
            log.error(f"Failed to open logs folder: {e}")
            self._notify_diagnostics("Could not open the logs folder. Check folder permissions.")

    def _create_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(f"Dalia v{APP_VERSION}", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Reparar cliente del LoL", self._on_repair_client),
            pystray.MenuItem("Open Mods Folder", self._on_open_mods),
            pystray.MenuItem("Open Logs folder", self._on_open_logs),
            pystray.MenuItem("Abrir Pengu Loader", self._on_open_pengu),
            pystray.MenuItem(
                lambda item: "Diagnosing Dalia startup..." if self._diagnostics_lock.locked() else "Diagnose Dalia startup",
                self._on_diagnose_startup,
                enabled=lambda item: not self._diagnostics_lock.locked(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Restart", self._on_restart),
            pystray.MenuItem("Quit", self._on_quit),
        )
    
    def _run_tray(self):
        try:
            self._base_icon_image = self._get_icon_image()
            icon_image = self._base_icon_image
            menu = self._create_menu()
            
            self.icon = pystray.Icon(
                "Dalia",
                icon_image,
                "Dalia",
                menu,
                default_action=self._on_icon_click
            )
            
            log.info("System tray icon started")
            self.icon.run_detached()
        except Exception as e:
            log.error(f"Failed to start system tray: {e}")
    
    def start(self):
        if self.tray_thread and self.tray_thread.is_alive():
            log.warning("System tray is already running")
            return
        
        try:
            self.tray_thread = threading.Thread(target=self._run_tray, daemon=True)
            self.tray_thread.start()
            log.info("System tray manager started - no console window")
        except Exception as e:
            log.error(f"Failed to start system tray manager: {e}")
    
    def stop(self):
        self._stop_event.set()
        if self._diagnostics_dialog:
            self._diagnostics_dialog.close()
        if self._diagnostics_thread and self._diagnostics_thread.is_alive():
            self._diagnostics_thread.join(timeout=TRAY_THREAD_JOIN_TIMEOUT_S)
        if self.icon:
            try:
                self.icon.stop()
                log.info("System tray icon stopped")
            except Exception as e:
                log.error(f"Failed to stop system tray icon: {e}")
        
        if self.tray_thread and self.tray_thread.is_alive():
            self.tray_thread.join(timeout=TRAY_THREAD_JOIN_TIMEOUT_S)
    
    def is_running(self) -> bool:
        return self.icon is not None and self.tray_thread is not None and self.tray_thread.is_alive()
    
    def wait_for_quit(self, timeout: Optional[float] = None) -> bool:
        return self._stop_event.wait(timeout)
    
    def set_status(self, status: str):
        max_wait = TRAY_READY_MAX_WAIT_S
        wait_interval = TRAY_READY_CHECK_INTERVAL_S
        elapsed = 0.0
        
        while (not self.icon or not self._base_icon_image) and elapsed < max_wait:
            threading.Event().wait(wait_interval)
            elapsed += wait_interval
        
        if not self.icon or not self._base_icon_image:
            return
        
        try:
            if status == "locked":
                if self._locked_icon_image:
                    self.icon.icon = self._locked_icon_image
                    log.info("Wilted icon shown")
            elif status == "unlocked":
                if self._unlocked_icon_image:
                    self.icon.icon = self._unlocked_icon_image
                    log.info("Bloomed icon shown")
            else:
                log.warning(f"Unknown status: {status}")
        except Exception as e:
            log.error(f"Failed to update tray icon: {e}")
    
    def set_title(self, title: str):
        try:
            if self.icon:
                self.icon.title = title
        except Exception as e:
            log.debug(f"Failed to update tray title: {e}")

    def set_downloading(self, is_downloading: bool):
        if is_downloading:
            self.set_status("locked")
        else:
            self.set_status("unlocked")
