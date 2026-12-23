import logging

log = logging.getLogger(__name__)


class FlowController:
    def __init__(self, shared_state):
        self.shared_state = shared_state
        self._injection_disconnect_active = False
        self._last_phase = None
    
    def should_process_payload(self) -> bool:
        current_phase = getattr(self.shared_state, "phase", None)
        if current_phase != self._last_phase:
            if current_phase == "ChampSelect":
                self._injection_disconnect_active = False
            self._last_phase = current_phase
        
        if self._injection_disconnect_active:
            if current_phase in {"ChampSelect", "FINALIZATION"} or getattr(
                self.shared_state, "own_champion_locked", False
            ):
                log.debug(
                    "[SkinMonitor] Resuming after injection disconnect (phase=%s)",
                    current_phase,
                )
                self._injection_disconnect_active = False
            else:
                return False
        
        if getattr(self.shared_state, "phase", None) == "Lobby" and getattr(
            self.shared_state, "is_swiftplay_mode", False
        ):
            return True
        
        if getattr(self.shared_state, "own_champion_locked", False):
            return True

        if current_phase == "ChampSelect" and getattr(
            self.shared_state, "locked_champ_id", None
        ) is not None:
            return True
        
        if getattr(self.shared_state, "phase", None) == "FINALIZATION":
            return True
        
        return False
    
    def force_disconnect(self) -> None:
        self._injection_disconnect_active = True
