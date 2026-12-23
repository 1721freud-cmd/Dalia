import sys
import ctypes
from pathlib import Path
from utils.core.logging import get_logger

log = get_logger()


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except (OSError, AttributeError) as e:
        log.debug(f"Failed to check admin status: {e}")
        return False


def request_admin_elevation():
    if is_admin():
        return False
    
    if getattr(sys, 'frozen', False):
        exe_path = sys.executable
    else:
        exe_path = sys.executable
        script_path = Path(sys.argv[0]).resolve()
    
    params = ' '.join([f'"{arg}"' if ' ' in arg else arg for arg in sys.argv[1:]])
    
    try:
        if getattr(sys, 'frozen', False):
            ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                exe_path,
                params,
                None,
                1
            )
        else:
            ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                exe_path,
                f'"{script_path}" {params}',
                None,
                1
            )
        
        sys.exit(0)
    except Exception as e:
        log.error(f"Failed to request elevation: {e}")
        return False
    
    return True


def show_message_box_threaded(message: str, title: str, flags: int = 0x40):
    import threading
    
    def show_dialog():
        try:
            final_flags = flags | 0x10000 | 0x40000 | 0x2000
            ctypes.windll.user32.MessageBoxW(
                None,
                message,
                title,
                final_flags
            )
        except Exception as e:
            log.error(f"Error showing message box '{title}': {e}")
    
    dialog_thread = threading.Thread(target=show_dialog, daemon=True)
    dialog_thread.start()


def show_admin_required_dialog():
    show_message_box_threaded(
        "Dalia requires Administrator privileges to function properly.\n\n"
        "The application will now request elevation.\n\n"
        "Click 'Yes' on the UAC prompt to continue.",
        "Administrator Rights Required",
        0x30
    )


def ensure_admin_rights():
    if not is_admin():
        show_admin_required_dialog()
        request_admin_elevation()
        sys.exit(1)
