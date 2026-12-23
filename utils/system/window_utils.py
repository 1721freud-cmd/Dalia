import os
import time
import sys
import ctypes
from ctypes import wintypes
from typing import Optional, Tuple
from config import WINDOW_CHECK_SLEEP_S


def is_windows() -> bool:
    return os.name == "nt"


if is_windows():
    user32 = ctypes.windll.user32
    try: 
        user32.SetProcessDPIAware()
    except Exception: 
        pass
    
    EnumWindows = user32.EnumWindows
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, ctypes.POINTER(ctypes.c_int))
    GetWindowTextW = user32.GetWindowTextW
    GetWindowTextLengthW = user32.GetWindowTextLengthW
    IsWindowVisible = user32.IsWindowVisible
    IsIconic = user32.IsIconic
    GetWindowRect = user32.GetWindowRect

    def _win_text(hwnd):
        n = GetWindowTextLengthW(hwnd)
        if n == 0: 
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def _win_rect(hwnd):
        r = wintypes.RECT()
        if not GetWindowRect(hwnd, ctypes.byref(r)): 
            return None
        return r.left, r.top, r.right, r.bottom

    _league_window_handle_cache = None
    _league_window_cache_time = 0.0
    _LEAGUE_WINDOW_CACHE_DURATION = 0.1
    
    def get_league_window_handle() -> Optional[int]:
        global _league_window_handle_cache, _league_window_cache_time
        
        current_time = time.time()
        
        if (_league_window_handle_cache is not None and 
            current_time - _league_window_cache_time < _LEAGUE_WINDOW_CACHE_DURATION):
            if IsWindowVisible(_league_window_handle_cache) and not IsIconic(_league_window_handle_cache):
                return _league_window_handle_cache
        
        found_handle = [None]
        
        def cb(hwnd, lparam):
            if not IsWindowVisible(hwnd) or IsIconic(hwnd):
                return True
            t = _win_text(hwnd).lower()
            if t == "league of legends" and "splash" not in t:
                w, h = 0, 0
                try:
                    client_rect = wintypes.RECT()
                    ctypes.windll.user32.GetClientRect(hwnd, ctypes.byref(client_rect))
                    w = client_rect.right
                    h = client_rect.bottom
                except Exception:
                    pass
                if w >= 640 and h >= 480:
                    found_handle[0] = hwnd
                    return False
            return True
        
        try:
            EnumWindows(EnumWindowsProc(cb), 0)
        except Exception:
            pass
        
        if found_handle[0]:
            _league_window_handle_cache = found_handle[0]
            _league_window_cache_time = current_time
        
        return found_handle[0]
    
    def get_league_window_rect_fast(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
        try:
            client_rect = wintypes.RECT()
            ctypes.windll.user32.GetClientRect(hwnd, ctypes.byref(client_rect))
            
            point = wintypes.POINT()
            point.x = 0
            point.y = 0
            ctypes.windll.user32.ClientToScreen(hwnd, ctypes.byref(point))
            
            left = point.x
            top = point.y
            right = left + client_rect.right
            bottom = top + client_rect.bottom
            
            return (left, top, right, bottom)
        except Exception:
            return None
    
    def find_league_window_rect(hint: str = "League") -> Optional[Tuple[int, int, int, int]]:
        hwnd = get_league_window_handle()
        if hwnd:
            rect = get_league_window_rect_fast(hwnd)
            if rect:
                return rect
        
        rects = []
        window_info = []
        
        def cb(hwnd, lparam):
            if not IsWindowVisible(hwnd) or IsIconic(hwnd): 
                return True
            t = _win_text(hwnd).lower()
            if t == "league of legends" and "splash" not in t:
                window_rect = _win_rect(hwnd)
                
                try:
                    from ctypes import windll
                    client_rect = wintypes.RECT()
                    windll.user32.GetClientRect(hwnd, ctypes.byref(client_rect))
                    
                    point = wintypes.POINT()
                    point.x = 0
                    point.y = 0
                    windll.user32.ClientToScreen(hwnd, ctypes.byref(point))
                    
                    l = point.x
                    t = point.y
                    r = l + client_rect.right
                    b = t + client_rect.bottom
                    
                    w, h = r - l, b - t
                    if w >= 640 and h >= 480: 
                        rects.append((l, t, r, b))
                        window_info.append({
                            'title': _win_text(hwnd),
                            'window_rect': window_rect,
                            'client_rect': (l, t, r, b),
                            'client_size': (w, h),
                            'hwnd': hwnd
                        })
                except Exception:
                    R = _win_rect(hwnd)
                    if R:
                        l, t, r, b = R
                        w, h = r - l, b - t
                        if w >= 640 and h >= 480: 
                            rects.append((l, t, r, b))
                            window_info.append({
                                'title': _win_text(hwnd),
                                'window_rect': R,
                                'client_rect': (l, t, r, b),
                                'client_size': (w, h),
                                'hwnd': hwnd
                            })
            return True
        
        EnumWindows(EnumWindowsProc(cb), 0)
        if rects:
            rects.sort(key=lambda xyxy: (xyxy[2] - xyxy[0]) * (xyxy[3] - xyxy[1]), reverse=True)
            find_league_window_rect.window_info = window_info
            
            if len(window_info) > 1:
                print(f"[DEBUG] Found {len(window_info)} League windows:")
                for i, info in enumerate(window_info):
                    print(f"  {i+1}. Title: '{info['title']}' | Client: {info['client_size']} | Window: {info['window_rect']}")
            
            return rects[0]
        return None


    def is_league_window_focused() -> bool:
        try:
            from ctypes import windll
            active_hwnd = windll.user32.GetForegroundWindow()
            if not active_hwnd:
                return False
            
            length = windll.user32.GetWindowTextLengthW(active_hwnd)
            if length == 0:
                return False
                
            buffer = ctypes.create_unicode_buffer(length + 1)
            windll.user32.GetWindowTextW(active_hwnd, buffer, length + 1)
            active_title = buffer.value.lower()
            
            return active_title == "league of legends"
            
        except Exception:
            return False
    
    def is_league_window_active() -> bool:
        return is_league_window_focused()

else:
    def find_league_window_rect(hint: str = "League") -> Optional[Tuple[int, int, int, int]]:
        return None

    def is_league_window_focused() -> bool:
        return False
    
    def is_league_window_active() -> bool:
        return False


def get_league_window_client_size(hint: str = "League") -> Optional[Tuple[int, int]]:
    rect = find_league_window_rect(hint)
    if rect:
        left, top, right, bottom = rect
        width = right - left
        height = bottom - top
        return (width, height)
    return None


def get_window_size() -> Optional[Tuple[int, int]]:
    return get_league_window_client_size()


def monitor_league_window():
    print("Starting League of Legends window monitoring...")
    print("Press Ctrl+C to stop")
    print("-" * 80)
    
    try:
        while True:
            rect = find_league_window_rect()
            
            if rect:
                if hasattr(find_league_window_rect, 'window_info') and find_league_window_rect.window_info:
                    for info in find_league_window_rect.window_info:
                        client_w, client_h = info['client_size']
                        print(f"League of Legends window size: {client_w}x{client_h} pixels")
                        break
                
                print("-" * 40)
            else:
                print("League of Legends window not found")
            
            time.sleep(WINDOW_CHECK_SLEEP_S)
            
    except KeyboardInterrupt:
        print("\nMonitoring stopped.")


def calculate_roi_from_proportions(window_rect: Tuple[int, int, int, int], 
                                 proportions: dict) -> Optional[Tuple[int, int, int, int]]:
    if not window_rect or not proportions:
        return None
    
    left, top, right, bottom = window_rect
    width = right - left
    height = bottom - top
    
    roi_abs = (
        int(left + width * proportions.get('x1_ratio', 0)),
        int(top + height * proportions.get('y1_ratio', 0)),
        int(left + width * proportions.get('x2_ratio', 1)),
        int(top + height * proportions.get('y2_ratio', 1))
    )
    
    return roi_abs


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ['-h', '--help']:
        print("Window utilities for League of Legends")
        print("Usage: python utils/window_utils.py")
        print("The script displays window size every second")
        print("Press Ctrl+C to stop")
        return
    
    monitor_league_window()


if __name__ == "__main__":
    main()
