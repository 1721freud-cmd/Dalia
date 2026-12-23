import copy
import os
import queue
import re
import sys
import threading
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import logging
import urllib3
from urllib3.exceptions import InsecureRequestWarning

from config import (
    LOG_MAX_FILE_SIZE_MB_DEFAULT,
    LOG_FILE_PATTERN,
    LOG_TIMESTAMP_FORMAT,
    LOG_SEPARATOR_WIDTH,
    UPDATER_LOG_FILE_PATTERN,
)

_STOP = object()

TRACE = 5
logging.addLevelName(TRACE, "TRACE")

def trace(self, message, *args, **kwargs):
    if self.isEnabledFor(TRACE):
        self._log(TRACE, message, args, **kwargs)

logging.Logger.trace = trace

_CURRENT_LOG_MODE = 'customer'
_FILE_HANDLER = None
_NAMED_LOGGERS: Dict[str, logging.Logger] = {}

def get_log_mode() -> str:
    return _CURRENT_LOG_MODE


class SizeRotatingCompositeHandler(logging.Handler):
    def __init__(self, base_path: Path, create_handler_fn, max_bytes: int):
        super().__init__()
        self.base_path = Path(base_path)
        self.create_handler_fn = create_handler_fn
        self.max_bytes = max_bytes
        self._index = 0
        self.current_path = self._compute_current_path()
        self.current_handler = self.create_handler_fn(self.current_path)
        self._stored_formatter = None

    def _compute_current_path(self) -> Path:
        if self._index == 0:
            return self.base_path
        return self.base_path.with_name(f"{self.base_path.name}.{self._index}")

    def _apply_stored_config(self):
        with suppress(Exception):
            self.current_handler.setLevel(self.level)
            if self._stored_formatter is not None:
                self.current_handler.setFormatter(self._stored_formatter)
            for flt in getattr(self, 'filters', []) or []:
                with suppress(Exception):
                    self.current_handler.addFilter(flt)

    def _maybe_rotate(self):
        try:
            try:
                current_size = self.current_path.stat().st_size
            except (OSError, ValueError):
                if self.current_path.exists():
                    return
                current_size = 0
            if current_size >= self.max_bytes:
                with suppress(Exception):
                    self.current_handler.close()
                self._index += 1
                self.current_path = self._compute_current_path()
                self.current_handler = self.create_handler_fn(self.current_path)
                self._apply_stored_config()
        except Exception:
            pass

    def emit(self, record):
        try:
            self._maybe_rotate()
            self.current_handler.emit(record)
        except Exception:
            pass

    def setFormatter(self, fmt):
        self._stored_formatter = fmt
        with suppress(Exception):
            self.current_handler.setFormatter(fmt)
        with suppress(Exception):
            super().setFormatter(fmt)

    def setLevel(self, level):
        with suppress(Exception):
            super().setLevel(level)
        with suppress(Exception):
            self.current_handler.setLevel(level)

    def addFilter(self, filter):
        with suppress(Exception):
            super().addFilter(filter)
        with suppress(Exception):
            self.current_handler.addFilter(filter)

    def close(self):
        with suppress(Exception):
            self.current_handler.close()
        with suppress(Exception):
            super().close()

def setup_logging(log_mode: str = 'customer', *, write_logs: bool = True):
    global _CURRENT_LOG_MODE, _FILE_HANDLER
    _CURRENT_LOG_MODE = log_mode
    if sys.stdout is not None and not hasattr(sys.stdout, 'name') or sys.stdout.name != os.devnull:
        try:
            sys.stdout.reconfigure(line_buffering=True)
        except (AttributeError, OSError):
            pass
    
    if sys.stderr is not None and not hasattr(sys.stderr, 'name') or sys.stderr.name != os.devnull:
        try:
            sys.stderr.reconfigure(line_buffering=True)
        except (AttributeError, OSError):
            pass
    
    class QueueHandler(logging.Handler):
        def __init__(self, target_handler, thread_name="LogQueueWorker"):
            super().__init__()
            self.target_handler = target_handler
            self.queue = queue.Queue(maxsize=1000)
            self.worker_thread = None
            self._stop_event = threading.Event()
            self._start_worker(thread_name)
        
        def _start_worker(self, thread_name):
            def worker():
                while True:
                    record = self.queue.get()
                    try:
                        if record is _STOP:
                            break
                        self.target_handler.handle(record)
                    except Exception:
                        pass
                    finally:
                        self.queue.task_done()
                self.target_handler.close()
            
            self.worker_thread = threading.Thread(target=worker, daemon=True, name=thread_name)
            self.worker_thread.start()
        
        def emit(self, record):
            if self._stop_event.is_set():
                return
            try:
                self.queue.put_nowait(copy.copy(record))
            except queue.Full:
                pass
        
        def close(self):
            with self.lock:
                stopping = not self._stop_event.is_set()
                self._stop_event.set()
            if stopping:
                try:
                    self.queue.put(_STOP, timeout=1.0)
                except queue.Full:
                    pass
            if self.worker_thread and self.worker_thread is not threading.current_thread():
                self.worker_thread.join(timeout=1.0)
            super().close()
    
    class SafeStreamHandler(logging.StreamHandler):
        def __init__(self, stream=None):
            if stream is None:
                import io
                stream = io.StringIO()
            super().__init__(stream)
        
        def emit(self, record):
            try:
                msg = self.format(record)
                stream = self.stream
                stream.write(msg + self.terminator)
                stream.flush()
            except (AttributeError, OSError, ValueError):
                pass
    
    if sys.stdout is not None and hasattr(sys.stdout, 'name') and sys.stdout.name == os.devnull:
        output_stream = sys.stderr if sys.stderr is not None else sys.stdout
    else:
        output_stream = sys.stdout if sys.stdout is not None else sys.stderr
    
    safe_handler = SafeStreamHandler(output_stream)
    
    if log_mode == 'customer':
        fmt = "%(_when)s | %(message)s"
        output_level = logging.INFO
    elif log_mode == 'verbose':
        fmt = "%(_when)s | %(levelname)-7s | %(message)s"
        output_level = logging.DEBUG
    else:
        fmt = "%(_when)s | %(levelname)-7s | %(name)-15s | %(funcName)-20s | %(message)s"
        output_level = TRACE if log_mode == 'debug' else logging.INFO

    class _Fmt(logging.Formatter):
        def format(self, record):
            record._when = time.strftime(self.datefmt, time.localtime(record.created))
            return super().format(record)

    safe_handler.setFormatter(_Fmt(fmt, datefmt="%H:%M:%S"))

    h = QueueHandler(safe_handler)
    
    file_handler = None
    log_file = None
    if write_logs:
        try:
            from .paths import get_user_data_dir
            logs_dir = get_user_data_dir() / "logs"
            logs_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime(LOG_TIMESTAMP_FORMAT)
            
            max_bytes = int(LOG_MAX_FILE_SIZE_MB_DEFAULT * 1024 * 1024)
            log_file = logs_dir / f"dalia_{timestamp}.log"
            def _factory_plain(p: Path):
                return logging.FileHandler(p, encoding='utf-8')
            file_handler = SizeRotatingCompositeHandler(log_file, _factory_plain, max_bytes)
            
            file_handler.setFormatter(_Fmt(fmt, datefmt="%Y-%m-%d %H:%M:%S"))
            file_handler.setLevel(output_level)

        except Exception as e:
            file_handler = None
            log_file = None
            print(f"Warning: Could not setup file logging: {e}", file=sys.stderr)
    
    _FILE_HANDLER = file_handler

    root = logging.getLogger()
    root.handlers.clear()
    
    root.addHandler(h)
    h.setLevel(output_level)

    if file_handler:
        file_queue = QueueHandler(file_handler, thread_name="LogFileWorker")
        file_queue.setLevel(file_handler.level)
        root.addHandler(file_queue)
    
    root.setLevel(TRACE)
    
    if sys.stdout is not None and not (hasattr(sys.stdout, 'name') and sys.stdout.name == os.devnull):
        try:
            logger = logging.getLogger("startup")
            
            if _CURRENT_LOG_MODE == 'customer':
                if log_file:
                    logger.info(f"Dalia Started (Log: {log_file.name})")
                else:
                    logger.info("Dalia Started (logs disabled)")
            else:
                logger.info("=" * LOG_SEPARATOR_WIDTH)
                if log_file:
                    logger.info(f"Dalia - Starting... (Log file: {log_file.name})")
                else:
                    logger.info("Dalia - Starting... (logs disabled)")
                logger.info("=" * LOG_SEPARATOR_WIDTH)
                
                if _CURRENT_LOG_MODE == 'debug':
                    logger.info("Debug mode: ON (ultra-detailed logs with function traces)")
                    if log_file:
                        logger.debug(f"Log file location: {log_file.absolute()}")
                elif _CURRENT_LOG_MODE == 'verbose':
                    logger.info("Verbose mode: ON (developer logs with technical details)")
                    if log_file:
                        logger.debug(f"Log file location: {log_file.absolute()}")
                    
        except (AttributeError, OSError):
            pass
    
    logging.getLogger("urllib3.connectionpool").setLevel(logging.WARNING)
    logging.getLogger("requests.packages.urllib3.connectionpool").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("websocket").setLevel(logging.CRITICAL)
    
    urllib3.disable_warnings(InsecureRequestWarning)
    

class _ThreadExceptionLogger:
    def __init__(self, previous_hook):
        self._previous_hook = previous_hook

    def __call__(self, args: threading.ExceptHookArgs) -> None:
        if args.exc_type is not SystemExit:
            thread_name = args.thread.name if args.thread is not None else "unknown"
            exc_info = args.exc_value if args.exc_value is not None else False
            get_logger().critical("Uncaught exception in thread %s: %s", thread_name, args.exc_type.__name__, exc_info=exc_info)
        self._previous_hook(args)


def install_uncaught_exception_logging() -> None:
    if isinstance(threading.excepthook, _ThreadExceptionLogger):
        return
    threading.excepthook = _ThreadExceptionLogger(threading.excepthook)


def get_logger(name: str = "tracer") -> logging.Logger:
    return logging.getLogger(name)


def get_log_file() -> Optional[Path]:
    handler = _FILE_HANDLER
    return None if handler is None else Path(handler.current_path)


def exit_now(code: int = 0) -> None:
    try:
        flusher = threading.Thread(target=logging.shutdown, daemon=True, name="LogFlushOnExit")
        flusher.start()
        flusher.join(timeout=2.0)
    finally:
        os._exit(code)


def get_named_logger(name: str, prefix: str, log_mode: str = None) -> logging.Logger:
    global _NAMED_LOGGERS

    if name in _NAMED_LOGGERS:
        return _NAMED_LOGGERS[name]

    if log_mode is None:
        log_mode = _CURRENT_LOG_MODE

    try:
        from .paths import get_user_data_dir
        logs_dir = get_user_data_dir() / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime(LOG_TIMESTAMP_FORMAT)
        max_bytes = int(LOG_MAX_FILE_SIZE_MB_DEFAULT * 1024 * 1024)

        base_path = logs_dir / f"{prefix}_{timestamp}.log"

        def _factory_plain(p: Path):
            return logging.FileHandler(p, encoding="utf-8")

        file_handler = SizeRotatingCompositeHandler(base_path, _factory_plain, max_bytes)

        if log_mode == "verbose":
            file_fmt = "%(_when)s | %(levelname)-7s | %(message)s"
        elif log_mode == "debug":
            file_fmt = "%(_when)s | %(levelname)-7s | %(name)-15s | %(funcName)-20s | %(message)s"
        else:
            file_fmt = "%(_when)s | %(message)s"

        class _FileFmt(logging.Formatter):
            def format(self, record):
                record._when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
                return super().format(record)

        file_handler.setFormatter(_FileFmt(file_fmt))

        if log_mode in ("verbose", "debug"):
            file_handler.setLevel(logging.DEBUG if log_mode != "debug" else TRACE)
        else:
            file_handler.setLevel(logging.INFO)

        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.addHandler(file_handler)
        logger.setLevel(TRACE)
        logger.propagate = False

        _NAMED_LOGGERS[name] = logger
        return logger
    except Exception as exc:
        fallback_logger = logging.getLogger(name)
        fallback_logger.setLevel(TRACE)
        fallback_logger.propagate = True
        fallback_logger.warning(f"Failed to configure dedicated logger '{name}': {exc}")
        _NAMED_LOGGERS[name] = fallback_logger
        return fallback_logger


def cleanup_logs():
    try:
        from .paths import get_user_data_dir
        logs_dir = get_user_data_dir() / "logs"
        if not logs_dir.exists():
            return

        log_files = []
        for pattern in (LOG_FILE_PATTERN, UPDATER_LOG_FILE_PATTERN):
            log_files.extend(logs_dir.glob(pattern))
        now = time.time()
        max_age_seconds = 24 * 60 * 60

        for log_file in log_files:
            try:
                mtime = log_file.stat().st_mtime
                if now - mtime > max_age_seconds:
                    log_file.unlink()
            except Exception:
                pass

    except Exception as e:
        print(f"Warning: Failed to cleanup logs: {e}", file=sys.stderr)


def _clear_log_file(log_file: Path):
    try:
        if log_file.exists():
            with open(log_file, 'w', encoding='utf-8') as f:
                f.write("")
            
            for backup_file in log_file.parent.glob(f"{log_file.name}.*"):
                if backup_file.is_file():
                    backup_file.unlink()
                    
    except Exception:
        pass


def cleanup_logs_on_startup():
    cleanup_logs()


def log_section(logger: logging.Logger, title: str, icon: str = "", details: dict = None, mode: str = None):
    if mode is None:
        mode = get_log_mode()
    
    if mode == 'customer':
        if details:
            detail_str = ", ".join(f"{k}: {v}" for k, v in details.items())
            logger.info(f"{icon} {title} ({detail_str})" if icon else f"{title} ({detail_str})")
        else:
            logger.info(f"{icon} {title}" if icon else title)
    else:
        logger.info("=" * LOG_SEPARATOR_WIDTH)
        logger.info(f"{icon} {title.upper()}" if icon else title.upper())
        if details:
            for key, value in details.items():
                logger.info(f"   {key}: {value}")
        logger.info("=" * LOG_SEPARATOR_WIDTH)


def log_event(logger: logging.Logger, event: str, icon: str = "", details: dict = None):
    logger.info(f"{icon} {event}" if icon else event)
    if details:
        for key, value in details.items():
            logger.info(f"   • {key}: {value}")


def log_action(logger: logging.Logger, action: str, icon: str = ""):
    logger.info(f"{icon} {action}" if icon else action)


def log_success(logger: logging.Logger, message: str, icon: str = ""):
    logger.info(f"{icon} {message}" if icon else message)


def log_status(logger: logging.Logger, status: str, value: any, icon: str = ""):
    logger.info(f"{icon} {status}: {value}" if icon else f"{status}: {value}")
