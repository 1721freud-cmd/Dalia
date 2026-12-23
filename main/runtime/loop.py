import time
from typing import Any

from state import SharedState
from lcu import LCUSkinScraper
from utils.core.logging import get_logger, log_section
from config import MAIN_LOOP_SLEEP, MAIN_LOOP_IDLE_SLEEP, MAIN_LOOP_STALL_THRESHOLD_S, CHROMA_PANEL_PROCESSING_THRESHOLD_S

log = get_logger()

_loop_state: dict[str, Any] = {}


def run_main_loop(state: SharedState, skin_scraper: LCUSkinScraper) -> None:
    last_phase = None
    last_loop_time = time.time()

    try:
        while not state.stop:
            loop_start = time.time()

            time_since_last_loop = loop_start - last_loop_time
            if time_since_last_loop > MAIN_LOOP_STALL_THRESHOLD_S:
                log.warning(f"Main loop stall detected: {time_since_last_loop:.1f}s since last iteration")
            last_loop_time = loop_start

            if state.stop:
                log.debug("[DEBUG] Main loop detected stop flag - exiting")
                break

            ph = state.phase
            if ph != last_phase:
                last_phase = ph

            ui_activity = False
            try:
                ui_activity = _process_ui_updates(state, skin_scraper)
            except Exception as e:
                log.debug(f"UI processing error: {e}")

            time.sleep(_compute_main_loop_sleep(state, ui_activity))
    except KeyboardInterrupt:
        log_section(log, "Shutting Down (Keyboard Interrupt)", "")
        log.debug(f"[DEBUG] Keyboard interrupt - setting state.stop = True")
        state.stop = True
    finally:
        log.debug(f"[DEBUG] Finally block - setting state.stop = True")
        state.stop = True


def _compute_main_loop_sleep(state: SharedState, ui_activity: bool) -> float:
    fast_loop = (
        ui_activity
        or state.champion_exchange_triggered
        or state.chroma_panel_open
        or state.pending_chroma_selection
    )
    return MAIN_LOOP_SLEEP if fast_loop else MAIN_LOOP_IDLE_SLEEP


def _process_ui_updates(state: SharedState, skin_scraper: LCUSkinScraper) -> bool:
    ui_activity = False

    if state.is_swiftplay_mode and state.ui_skin_id:
        current_skin_id = state.ui_skin_id
        current_skin_name = state.ui_last_text or f"Skin {current_skin_id}"
        from utils.core.utilities import get_champion_id_from_skin_id
        champion_id = get_champion_id_from_skin_id(current_skin_id)
        champion_name = None
        if skin_scraper:
            if not skin_scraper.cache.is_loaded_for_champion(champion_id):
                skin_scraper.scrape_champion_skins(champion_id)
            if skin_scraper.cache.is_loaded_for_champion(champion_id):
                champion_name = skin_scraper.cache.champion_name
    elif state.last_hovered_skin_id and state.locked_champ_id:
        current_skin_id = state.last_hovered_skin_id
        current_skin_name = state.last_hovered_skin_key
        champion_id = state.locked_champ_id

        champion_name = None
        if skin_scraper and skin_scraper.cache.is_loaded_for_champion(state.locked_champ_id):
            champion_name = skin_scraper.cache.champion_name
    else:
        current_skin_id = None
        champion_id = None
        champion_name = None
        current_skin_name = None

    if state.is_swiftplay_mode and state.ui_skin_id is None:
        has_extracted_mods = state.swiftplay_extracted_mods and len(state.swiftplay_extracted_mods) > 0
        if not has_extracted_mods:
            if not _loop_state.get('swiftplay_ui_hidden'):
                try:
                    from ui.core.user_interface import get_user_interface
                    user_interface = get_user_interface(state, skin_scraper)
                    if user_interface.is_ui_initialized():
                        if user_interface.chroma_ui:
                            user_interface.chroma_ui.hide()
                        with user_interface.lock:
                            user_interface.current_skin_id = None
                            user_interface.current_skin_name = None
                            user_interface.current_champion_name = None
                            user_interface.current_champion_id = None
                        _loop_state['swiftplay_ui_hidden'] = True
                        log.debug("[MAIN] Hiding UI - no skin detected in Swiftplay mode (reset skin state)")
                except Exception as e:
                    log.debug(f"[MAIN] Error hiding UI: {e}")
        else:
            _loop_state['swiftplay_ui_hidden'] = False

    if current_skin_id:
        ui_activity = True

        if state.reset_skin_notification:
            _loop_state.pop('last_notified_skin_id', None)
            state.reset_skin_notification = False
            log.debug("[MAIN] Reset skin notification debouncing for new ChampSelect")

        last_notified = _loop_state.get('last_notified_skin_id')
        should_notify = (last_notified is None or last_notified != current_skin_id)

        if should_notify:
            try:
                from ui.core.user_interface import get_user_interface
                user_interface = get_user_interface(state, skin_scraper)
                if user_interface.is_ui_initialized():
                    champ_id_for_ui = champion_id if state.is_swiftplay_mode else state.locked_champ_id
                    user_interface.show_skin(current_skin_id, current_skin_name or f"Skin {current_skin_id}", champion_name, champ_id_for_ui)
                    log.info(f"[MAIN] Notified UI of skin change: {current_skin_id} - '{current_skin_name}'")
                    _loop_state['last_notified_skin_id'] = current_skin_id
                    _loop_state.pop('swiftplay_ui_hidden', None)
                    log.debug("[MAIN] Reset UI hide flag - skin detected")
                else:
                    if _loop_state.get('ui_not_initialized_logged') != current_skin_id:
                        log.debug(f"[MAIN] UI not initialized yet - skipping skin notification for {current_skin_id}")
                        _loop_state['ui_not_initialized_logged'] = current_skin_id
            except Exception as e:
                log.error(f"[MAIN] Failed to notify UI: {e}")

    from ui.core.user_interface import get_user_interface
    user_interface = get_user_interface(state, skin_scraper)

    pending_operations = user_interface.has_pending_operations()
    if pending_operations:
        ui_activity = True
        log.debug("[MAIN] Processing pending UI operations")
    user_interface.process_pending_operations()

    if state.champion_exchange_triggered:
        try:
            state.champion_exchange_triggered = False
            if user_interface.is_ui_initialized():
                ui_activity = True
                log.info("[MAIN] Champion exchange detected - hiding UI elements")

        except Exception as e:
            log.error(f"[MAIN] Failed to hide UI during champion exchange: {e}")

    if user_interface.is_ui_initialized() and user_interface.chroma_ui and user_interface.chroma_ui.chroma_selector and user_interface.chroma_ui.chroma_selector.panel:
        panel = user_interface.chroma_ui.chroma_selector.panel
        panel_has_work = (
            state.chroma_panel_open
            or state.pending_chroma_selection
            or getattr(panel, "pending_show", None) is not None
            or getattr(panel, "pending_hide", False)
            or getattr(panel, "pending_create", False)
            or getattr(panel, "pending_destroy", False)
            or getattr(panel, "pending_rebuild", False)
        )

        if panel_has_work:
            ui_activity = True
            chroma_start = time.time()
            panel.process_pending()
            panel.update_positions()
            chroma_elapsed = time.time() - chroma_start
            if chroma_elapsed > CHROMA_PANEL_PROCESSING_THRESHOLD_S:
                log.warning(f"[WATCHDOG] Chroma panel processing took {chroma_elapsed:.2f}s")

    if user_interface.is_ui_initialized():
        user_interface.check_resolution_and_update()

    return ui_activity
