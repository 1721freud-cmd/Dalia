import socket
from pathlib import Path
from typing import Optional

from utils.core.logging import get_logger

log = get_logger()


def get_champion_id_from_skin_id(skin_id: int) -> int:
    return skin_id // 1000


def is_default_skin(skin_id: int) -> bool:
    return skin_id % 1000 == 0


def is_owned(skin_id: int, owned_skin_ids: set) -> bool:
    return is_default_skin(skin_id) or (skin_id in owned_skin_ids)


def is_chroma_id(skin_id: int, chroma_id_map: Optional[dict]) -> bool:
    if skin_id in (145071, 103086, 103087, 99991, 99992, 99993, 99994, 99995, 99996, 99997, 99998, 99999, 82998, 82999, 25999, 875998, 875999, 147002, 147003, 21997, 21998, 21999):
        return True
    
    if chroma_id_map is not None:
        return skin_id in chroma_id_map
    
    return False


def get_base_skin_id_for_chroma(chroma_id: int, chroma_id_map: Optional[dict]) -> Optional[int]:
    try:
        if 99991 <= chroma_id <= 99999:
            return 99007
        
        if chroma_id in (82998, 82999):
            return 82054
        
        if chroma_id == 25999:
            return 25080
        
        if chroma_id in (875998, 875999):
            return 875066
        
        if chroma_id in (147002, 147003):
            return 147001
        
        if chroma_id in (21997, 21998, 21999):
            return 21016
        
        if chroma_id == 99007:
            return 99007
        
        if chroma_id == 82054:
            return 82054
        
        if chroma_id == 25080:
            return 25080

        if chroma_id == 875066:
            return 875066

        if chroma_id == 147001:
            return 147001

        if chroma_id == 21016:
            return 21016

        if chroma_id == 145070:
            return 145070
        
        if chroma_id == 145071:
            return 145070
        
        if chroma_id == 103085:
            return 103085
        
        if chroma_id == 103086:
            return 103085
        
        if chroma_id == 103087:
            return 103085
        
        if chroma_id_map is not None:
            chroma_data = chroma_id_map.get(chroma_id)
            if chroma_data:
                return chroma_data.get('skinId')
        
        return None
        
    except Exception as e:
        log.debug(f"[UTILITIES] Error getting base skin ID for chroma {chroma_id}: {e}")
        return None


def is_base_skin_of_chroma_set(skin_id: int, chroma_id_map: Optional[dict]) -> bool:
    if chroma_id_map is not None:
        for chroma_id, chroma_data in chroma_id_map.items():
            if chroma_data and chroma_data.get('skinId') == skin_id:
                return True
    
    special_base_skins = [99007, 82054, 25080, 145070, 103085, 21016]
    if skin_id in special_base_skins:
        return True
    
    return False


def is_base_skin(skin_id: int, chroma_id_map: Optional[dict]) -> bool:
    return not is_chroma_id(skin_id, chroma_id_map)


def is_base_skin_owned(skin_id: int, owned_skin_ids: set, chroma_id_map: Optional[dict]) -> bool:
    if is_base_skin(skin_id, chroma_id_map):
        return is_owned(skin_id, owned_skin_ids)
    else:
        base_skin_id = get_base_skin_id_for_chroma(skin_id, chroma_id_map)
        return is_owned(base_skin_id, owned_skin_ids) if base_skin_id is not None else False


def is_selectable_owned(skin_id: int, owned_skin_ids: set, chroma_id_map: Optional[dict]) -> bool:
    if skin_id not in owned_skin_ids:
        return False
    base_skin_id = get_base_skin_id_for_chroma(skin_id, chroma_id_map)
    return base_skin_id is None or is_owned(base_skin_id, owned_skin_ids)


def find_free_port(start_port: int = 50000, max_attempts: int = 100) -> Optional[int]:
    for port in range(start_port, start_port + max_attempts):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('127.0.0.1', port))
                log.debug(f"[UTILITIES] Found free port: {port}")
                return port
        except OSError:
            continue
    
    log.warning(f"[UTILITIES] No free port found in range {start_port}-{start_port + max_attempts - 1}")
    return None


def get_bridge_port_file() -> Path:
    from utils.core.paths import get_state_dir
    return get_state_dir() / "bridge_port.txt"


def write_bridge_port(port: int) -> bool:
    try:
        port_file = get_bridge_port_file()
        port_file.write_text(str(port), encoding='utf-8')
        log.debug(f"[UTILITIES] Wrote bridge port {port} to {port_file}")
        return True
    except Exception as e:
        log.warning(f"[UTILITIES] Failed to write bridge port: {e}")
        return False


def read_bridge_port() -> Optional[int]:
    try:
        port_file = get_bridge_port_file()
        if not port_file.exists():
            return None
        port_str = port_file.read_text(encoding='utf-8').strip()
        port = int(port_str)
        if port > 0:
            return port
    except Exception as e:
        log.debug(f"[UTILITIES] Failed to read bridge port: {e}")
    return None


def delete_bridge_port_file() -> bool:
    try:
        port_file = get_bridge_port_file()
        if port_file.exists():
            port_file.unlink()
            log.debug(f"[UTILITIES] Deleted bridge port file {port_file}")
        return True
    except Exception as e:
        log.warning(f"[UTILITIES] Failed to delete bridge port file: {e}")
        return False
