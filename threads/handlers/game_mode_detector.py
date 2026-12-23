import logging
import traceback
from injection.classic import is_classic_game_mode
from lcu import LCU
from lcu.core.lockfile import SWIFTPLAY_MODES, SWIFTPLAY_QUEUE_IDS
from state import SharedState
from utils.core.logging import get_logger

log = get_logger()


class GameModeDetector:
    def __init__(self, lcu: LCU, state: SharedState):
        self.lcu = lcu
        self.state = state
    
    def detect_game_mode(self):
        old_swiftplay_mode = self.state.is_swiftplay_mode
        new_swiftplay_mode = False

        try:
            if not self.lcu.ok:
                log.info("[WS] LCU not connected - cannot detect game mode, defaulting to non-swiftplay")
                if old_swiftplay_mode:
                    log.info(f"[WS] Swiftplay mode flag reset: {old_swiftplay_mode} → False")
                self.state.is_swiftplay_mode = False
                return

            session = self.lcu.get("/lol-gameflow/v1/session")
            if not session:
                log.info("[WS] No game session data available, defaulting to non-swiftplay")
                if old_swiftplay_mode:
                    log.info(f"[WS] Swiftplay mode flag reset: {old_swiftplay_mode} → False")
                self.state.is_swiftplay_mode = False
                return

            game_mode = None
            map_id = None
            queue_id = None

            if "gameData" in session:
                game_data = session.get("gameData", {})
                if "queue" in game_data:
                    queue = game_data.get("queue", {})
                    game_mode = queue.get("gameMode")
                    map_id = queue.get("mapId")
                    queue_id = queue.get("queueId")

            if queue_id is None:
                queue_id = session.get("queueId")

            if queue_id is None:
                champ_session = self.lcu.get("/lol-champ-select/v1/session")
                if champ_session and isinstance(champ_session, dict):
                    queue_id = champ_session.get("queueId")

            self.state.current_game_mode = game_mode
            self.state.current_map_id = map_id
            self.state.current_queue_id = queue_id

            if queue_id in SWIFTPLAY_QUEUE_IDS:
                new_swiftplay_mode = True

            if isinstance(game_mode, str) and game_mode.upper() in SWIFTPLAY_MODES:
                new_swiftplay_mode = True

            self.state.is_swiftplay_mode = new_swiftplay_mode

            if old_swiftplay_mode != new_swiftplay_mode:
                log.info(f"[WS] Swiftplay mode flag updated: {old_swiftplay_mode} → {new_swiftplay_mode}")

            log.info(f"[WS] Queue ID: {queue_id}")

            if map_id == 12 or game_mode == "ARAM":
                log.info("[WS] ARAM mode detected - chroma panel will use ARAM background")
            elif is_classic_game_mode(game_mode):
                log.info("[WS] Rift Classic mode detected - skins will come from the Rift Classic skin library")
            elif map_id == 11 or game_mode == "CLASSIC":
                log.info("[WS] Summoner's Rift mode detected - chroma panel will use SR background")
            elif new_swiftplay_mode:
                log.info(f"[WS] {game_mode} mode detected - will trigger early skin detection in lobby")
                log.info("[WS] Swiftplay-like mode: Champion selection and skin detection will happen in lobby phase")
            else:
                log.info(f"[WS] Unknown game mode ({game_mode}, Map ID: {map_id}) - defaulting to SR background")

        except Exception as e:
            log.warning(f"[WS] Error detecting game mode: {e}")
            log.warning(f"[WS] Traceback: {traceback.format_exc()}")
