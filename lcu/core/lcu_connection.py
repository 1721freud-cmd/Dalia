import time
import threading
from pathlib import Path
from typing import List, Optional

import requests

from utils.core.logging import get_logger, log_section, log_success

from .lockfile import find_lockfile, lockfile_folders, parse_lockfile, find_process_credentials

log = get_logger()


class LCUConnection:
    def __init__(self, lockfile_path: Optional[str] = None):
        self.ok = False
        self.port = None
        self.pw = None
        self.base = None
        self.session = self._prepare_session()
        self._explicit_lockfile = lockfile_path
        self.lf_path = None
        self._seen_lockfile_dir: Optional[str] = None
        self.lf_mtime = 0.0
        self._next_credentials_check = 0.0
        self._lock = threading.RLock()
        self._init_from_lockfile()

    def _prepare_session(self) -> requests.Session:
        session = requests.Session()
        session.verify = False
        session.trust_env = False
        session.proxies.update({
            "http": None,
            "https": None,
        })
        return session
    
    def _init_from_lockfile(self):
        previous_path = self.lf_path
        lf = find_lockfile(self._explicit_lockfile)
        self.lf_path = lf
        if lf:
            self._seen_lockfile_dir = str(Path(lf).parent)
        self._next_credentials_check = time.monotonic() + 1.0
        
        try:
            lockfile_data = parse_lockfile(lf) if lf else None
            source = "lockfile"
            if not lockfile_data:
                lockfile_data = find_process_credentials()
                source = "client process"
                if not lockfile_data:
                    self._disable("LCU credentials unavailable")
                    return
            
            new_credentials = (lockfile_data.port, lockfile_data.password)
            current_credentials = (self.port, self.pw)
            same_connection = (
                self.ok
                and previous_path == lf
                and current_credentials == new_credentials
            )

            try:
                self.lf_mtime = Path(lf).stat().st_mtime if lf else 0.0
            except (OSError, IOError) as e:
                log.debug(f"Failed to get lockfile mtime: {e}")
                self.lf_mtime = time.time()

            if same_connection:
                return

            self.port, self.pw = new_credentials
            self.base = f"https://127.0.0.1:{self.port}"
            self.session = self._prepare_session()
            self.session.auth = ("riot", self.pw)
            self.session.headers.update({"Content-Type": "application/json"})
            self.ok = True
            log_section(log, "LCU Connected", "", {"Port": self.port, "Status": "Ready", "Source": source})
        except Exception as e:
            self._disable(f"LCU unavailable: {e}")
    
    def _disable(self, reason: str):
        if self.ok: 
            log.debug(f"LCU disabled: {reason}")
        self.ok = False
        self.base = None
        self.port = None
        self.pw = None
        self.session = self._prepare_session()
    
    def lockfile_folders(self) -> List[Path]:
        return lockfile_folders(self._explicit_lockfile, [self._seen_lockfile_dir])

    def refresh_if_needed(self, force: bool = False):
        with self._lock:
            if not force and time.monotonic() < self._next_credentials_check:
                return
            old = (self.port, self.pw)
            self._init_from_lockfile()
            new = (self.port, self.pw)
            if self.ok and old != new:
                log_success(log, f"LCU reloaded (port={self.port})", "")

    def websocket_credentials(self):
        with self._lock:
            if not self.ok or not self.port or not self.pw:
                return None
            return self.port, self.pw
