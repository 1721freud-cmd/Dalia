from config import LCU_API_TIMEOUT_S
from utils.core.logging import get_logger

log = get_logger()


class LCUSkinSelection:
    def __init__(self, api, connection):
        self.api = api
        self.connection = connection
    
    def set_selected_skin(self, action_id: int, skin_id: int) -> bool:
        if not self.connection.ok:
            self.connection.refresh_if_needed()
            if not self.connection.ok:
                log.warning("LCU set_selected_skin failed: LCU not connected")
                return False
        
        try:
            response = self.api.patch(
                f"/lol-champ-select/v1/session/actions/{action_id}",
                {"selectedSkinId": skin_id},
                LCU_API_TIMEOUT_S
            )
            if response is not None and response.status_code in (200, 204):
                return True
            else:
                status_code = response.status_code if response is not None else "None"
                response_text = response.text[:200] if response is not None else "No response"
                log.warning(f"LCU set_selected_skin failed: status={status_code}, response={response_text}")
                return False
        except Exception as e:
            log.warning(f"LCU set_selected_skin exception: {e}")
            return False
    
    def set_my_selection_skin(self, skin_id: int) -> bool:
        if not self.connection.ok:
            self.connection.refresh_if_needed()
            if not self.connection.ok:
                log.warning("LCU set_my_selection_skin failed: LCU not connected")
                return False
        
        try:
            response = self.api.patch(
                f"/lol-champ-select/v1/session/my-selection",
                {"selectedSkinId": skin_id},
                LCU_API_TIMEOUT_S
            )
            if response is not None and response.status_code in (200, 204):
                return True
            else:
                status_code = response.status_code if response is not None else "None"
                response_text = response.text[:200] if response is not None else "No response"
                log.warning(f"LCU set_my_selection_skin failed: status={status_code}, response={response_text}")
                return False
        except Exception as e:
            log.warning(f"LCU set_my_selection_skin exception: {e}")
            return False
