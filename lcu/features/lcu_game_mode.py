from typing import Optional

from ..core.lockfile import SWIFTPLAY_MODES


class LCUGameMode:
    def __init__(self, properties):
        self.properties = properties
    
    @property
    def game_mode(self) -> Optional[str]:
        session = self.properties.game_session
        if session and isinstance(session, dict):
            return session.get("gameData", {}).get("gameMode")
        return None
    
    @property
    def map_id(self) -> Optional[int]:
        session = self.properties.game_session
        if session and isinstance(session, dict):
            return session.get("gameData", {}).get("mapId")
        return None
    
    @property
    def is_aram(self) -> bool:
        return self.map_id == 12 or self.game_mode == "ARAM"
    
    @property
    def is_sr(self) -> bool:
        return self.map_id == 11 or self.game_mode == "CLASSIC"
    
    @property
    def is_swiftplay(self) -> bool:
        game_mode = self.game_mode
        return isinstance(game_mode, str) and game_mode.upper() in SWIFTPLAY_MODES
