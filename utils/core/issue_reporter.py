from __future__ import annotations

import re
import secrets
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, NamedTuple, Optional

from utils.core.logging import get_logger
from utils.core.paths import get_user_data_dir

log = get_logger()

_LOCK = threading.Lock()
_LAST: Dict[str, float] = {}

_ALLOWED_CODES = {
    'BASE_SKIN_FORCE_SLOW',
    'BASE_SKIN_VERIFY_FAILED',
    'GAME_FILES_NEED_REPAIR',
    'INJECTION_FILES_LOCKED',
    'INJECTION_GAME_RUNNING',
    'INJECTION_OLD_GAME_RUNNING',
    'PENGU_ACTIVATION_FAILED',
    'PENGU_INJECTION_FAILED',
}

_SETUP_CODES = {
    'PENGU_ACTIVATION_FAILED',
    'PENGU_INJECTION_FAILED',
}

EARLIER_REPORTS_KEPT_S = 7 * 24 * 3600

SESSION_START = time.time()

SESSION_ID = secrets.token_hex(4)

_STAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
_STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?: \[([A-Za-z0-9_]+)\])?(?: #([0-9a-f]+))?$")
_OLD_STAMP = re.compile(r"^([A-Za-z]{3}) (\d{1,2}) (\d{1,2}):(\d{2})$")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


class Stamp(NamedTuple):
    when: Optional[float]
    code: str
    session: str


def parse_stamp(stamp: str, now: Optional[float] = None) -> Stamp:
    stamp = (stamp or "").strip()
    try:
        m = _STAMP.match(stamp)
        if m:
            return Stamp(datetime.strptime(m.group(1), _STAMP_FORMAT).timestamp(), m.group(2) or "",
                         m.group(3) or "")
        m = _OLD_STAMP.match(stamp)
        if m:
            current = datetime.fromtimestamp(time.time() if now is None else now)
            month = _MONTHS.index(m.group(1).lower()) + 1
            day, hour, minute = int(m.group(2)), int(m.group(3)), int(m.group(4))
            for year in (current.year, current.year - 1):
                try:
                    when = datetime(year, month, day, hour, minute)
                except ValueError:
                    continue
                if when <= current:
                    return Stamp(when.timestamp(), "", "")
    except Exception:
        pass
    return Stamp(None, "", "")


def in_this_session(stamp: Stamp) -> bool:
    return stamp.session == SESSION_ID


def start_session() -> None:
    global SESSION_START, SESSION_ID
    SESSION_START = time.time()
    SESSION_ID = secrets.token_hex(4)
    cutoff = SESSION_START - EARLIER_REPORTS_KEPT_S

    def stale(line: str, fix: str) -> bool:
        stamp = parse_stamp(line.split(" | ", 1)[0], SESSION_START)
        return stamp.code in _SETUP_CODES or (stamp.when is not None and stamp.when < cutoff)

    remove_issues(stale)


def resolve_issue(code: str, message: Optional[str] = None) -> None:
    def resolved(line: str, fix: str) -> bool:
        stamp = parse_stamp(line.split(" | ", 1)[0])
        return stamp.code == code or (not stamp.code and message is not None and message in line)

    remove_issues(resolved)


def _issues_path():
    base_dir = get_user_data_dir()
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir / "dalia_diagnostics.txt"


def report_issue(
    code: str,
    severity: str,
    message: str,
    *,
    details: Optional[Dict[str, Any]] = None,
    hint: Optional[str] = None,
    dedupe_window_s: float = 3.0,
) -> None:
    try:
        if code not in _ALLOWED_CODES:
            return

        now = time.time()
        details = details or {}

        key = f"{code}|{message}"
        last = _LAST.get(key, 0.0)
        if (now - last) < float(dedupe_window_s):
            return
        _LAST[key] = now

        stamp = f"{time.strftime(_STAMP_FORMAT, time.localtime(now))} [{code}] #{SESSION_ID}"
        lines = [f"{stamp} | {message}".rstrip()]
        if hint:
            lines.append(f"Fix: {hint}".rstrip())
        line = "\n".join(lines) + "\n"

        with _LOCK:
            p = _issues_path()

            try:
                if p.exists() and p.stat().st_size > 1_500_000:
                    txt = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-4000:]
                    p.write_text("\n".join(txt) + "\n", encoding="utf-8")
            except Exception as e:
                log.debug("[ISSUES] Could not trim diagnostics file: %s", e)

            with p.open("a", encoding="utf-8", errors="ignore") as f:
                f.write(line)
    except Exception as e:
        log.debug("[ISSUES] Could not write diagnostics entry %s: %s", code, e)


def read_issues_tail(*, max_lines: int = 60) -> list[str]:
    try:
        p = _issues_path()
        if not p.exists():
            return []
        with _LOCK:
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        if max_lines <= 0:
            return []
        return lines[-int(max_lines):]
    except Exception as e:
        log.debug("[ISSUES] Could not read diagnostics file: %s", e)
        return []


def remove_issues(should_remove: Callable[[str, str], bool]) -> bool:
    try:
        with _LOCK:
            p = _issues_path()
            if not p.exists():
                return True
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
            kept: list[str] = []
            removed = False
            i = 0
            while i < len(lines):
                line = lines[i]
                fix = ""
                if " | " in line and i + 1 < len(lines) and lines[i + 1].startswith("Fix:"):
                    fix = lines[i + 1]
                    i += 1
                if " | " in line and should_remove(line, fix):
                    removed = True
                else:
                    kept.append(line)
                    if fix:
                        kept.append(fix)
                i += 1
            if removed:
                p.write_text("\n".join(kept) + "\n" if kept else "", encoding="utf-8")
        return True
    except Exception as e:
        log.debug("[ISSUES] Could not remove diagnostics entries: %s", e)
        return False
