import threading
import time
from dataclasses import dataclass
from typing import List, Tuple, Optional, Callable

from config import THREAD_JOIN_TIMEOUT_S
from utils.core.logging import get_logger, log_success, log_action

log = get_logger()


@dataclass
class ManagedThread:
    name: str
    thread: threading.Thread
    stop_method: Optional[Callable] = None


class ThreadManager:
    def __init__(self):
        self.threads: List[ManagedThread] = []
        self.lock = threading.Lock()
        
    def register(self, name: str, thread: threading.Thread, 
                 stop_method: Optional[Callable] = None) -> None:
        with self.lock:
            managed = ManagedThread(name=name, thread=thread, stop_method=stop_method)
            self.threads.append(managed)
            log.debug(f"Registered thread: {name}")
    
    def start_all(self) -> None:
        with self.lock:
            for managed in self.threads:
                if not managed.thread.is_alive():
                    managed.thread.start()
                    log.debug(f"Started thread: {managed.name}")
    
    def stop_all(self, timeout: float = THREAD_JOIN_TIMEOUT_S) -> Tuple[List[str], float]:
        cleanup_start = time.time()
        still_alive = []
        
        log_action(log, "Stopping all managed threads", "")
        
        with self.lock:
            threads_copy = list(self.threads)
        
        for managed in threads_copy:
            if managed.stop_method and managed.thread.is_alive():
                try:
                    log.debug(f"Calling stop method for {managed.name}")
                    managed.stop_method()
                except Exception as e:
                    log.warning(f"Error calling stop method for {managed.name}: {e}")
        
        for managed in threads_copy:
            if managed.thread.is_alive():
                log.debug(f"Waiting for {managed.name} thread...")
                managed.thread.join(timeout=timeout)
                
                if managed.thread.is_alive():
                    log.warning(f"{managed.name} thread did not stop within {timeout}s timeout")
                    still_alive.append(managed.name)
                else:
                    log_success(log, f"{managed.name} thread stopped", "")
        
        elapsed = time.time() - cleanup_start
        return still_alive, elapsed
    
    @property
    def alive_threads(self) -> List[str]:
        with self.lock:
            return [m.name for m in self.threads if m.thread.is_alive()]
    
    def get_thread(self, name: str) -> Optional[threading.Thread]:
        with self.lock:
            for managed in self.threads:
                if managed.name == name:
                    return managed.thread
        return None
    
    def wait_for_all(self, timeout: Optional[float] = None) -> bool:
        start = time.time()
        
        with self.lock:
            threads_copy = list(self.threads)
        
        for managed in threads_copy:
            if timeout is not None:
                remaining = timeout - (time.time() - start)
                if remaining <= 0:
                    return False
                managed.thread.join(timeout=remaining)
            else:
                managed.thread.join()
        
        return all(not m.thread.is_alive() for m in threads_copy)


def create_daemon_thread(target: Callable, name: str = None) -> threading.Thread:
    thread = threading.Thread(target=target, daemon=True, name=name)
    return thread
