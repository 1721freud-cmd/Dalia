import logging
import threading
import time
from typing import TYPE_CHECKING, Callable, Optional

from config import BASE_SKIN_VERIFICATION_WAIT_S, LOG_SEPARATOR_WIDTH
from lcu import LCU
from state import SharedState
from utils.core.issue_reporter import report_issue
from utils.core.logging import get_logger, log_action
from utils.core.junction import is_junction
from utils.core.utilities import is_default_skin, is_selectable_owned
from injection.config.base_skin_tracker import (
    cancel_tracking as _cancel_skin_tracking,
    on_skin_confirmed as _on_skin_confirmed,
    start_tracking as _start_skin_tracking,
)
from injection.game.game_monitor import make_game_ended_callback
from injection.mods.manifest import find_saved_mod
from injection.mods.mod_source import ModSource

if TYPE_CHECKING:
    from injection.mods.storage import ModStorageService

log = get_logger()


class InjectionTrigger:
    def __init__(
        self,
        lcu: LCU,
        state: SharedState,
        injection_manager=None,
        skin_scraper=None,
    ):
        self.lcu = lcu
        self.state = state
        self.injection_manager = injection_manager
        self.skin_scraper = skin_scraper
        self._last_refusal: Optional[tuple] = None

    def _warn_refusal_once(self, reason: str, skin_id, champion_id) -> None:
        key = (reason, skin_id, champion_id)
        if key == self._last_refusal:
            return
        self._last_refusal = key
        log.warning(
            "[INJECT] Refusing to inject skin %s for champion %s: %s",
            skin_id,
            champion_id,
            reason,
        )

    def _get_compatible_skin_ids(self, skin_id: int | str) -> set[int]:
        try:
            requested = int(skin_id)
        except (TypeError, ValueError):
            return set()

        compatible = {requested}
        cache = getattr(self.skin_scraper, "cache", None)
        chroma_map = getattr(cache, "chroma_id_map", None)
        if chroma_map and requested in chroma_map:
            try:
                compatible.add(int(chroma_map[requested]["skinId"]))
            except (KeyError, TypeError, ValueError):
                pass
        return compatible

    def _is_selectable_owned(self, skin_id: Optional[int], owned_skin_ids: set) -> bool:
        cache = getattr(self.skin_scraper, "cache", None)
        chroma_map = getattr(cache, "chroma_id_map", None)
        return is_selectable_owned(skin_id, owned_skin_ids or set(), chroma_map)

    @staticmethod
    def _get_entry_target_skin_ids(entry) -> set[int]:
        try:
            target_ids = getattr(entry, "target_skin_ids", ()) or ()
            return {int(value) for value in target_ids if int(value) > 0}
        except (AttributeError, TypeError, ValueError):
            try:
                return {int(entry.skin_id)}
            except (AttributeError, TypeError, ValueError):
                return set()

    @staticmethod
    def _get_custom_skin_carrier_name(
        custom_mod: dict,
        fallback_champion_id: Optional[int] = None,
        selected_chroma_id: Optional[int] = None,
    ) -> Optional[str]:
        try:
            target_skin_id = int(custom_mod.get("skin_id"))
        except (TypeError, ValueError):
            return None

        champion_value = custom_mod.get("champion_id") or fallback_champion_id
        try:
            champion_id = int(champion_value)
        except (TypeError, ValueError):
            return None

        if target_skin_id <= 0:
            return None

        carrier_id = target_skin_id
        carrier_prefix = "skin"
        try:
            selected_chroma = int(selected_chroma_id) if selected_chroma_id else None
        except (TypeError, ValueError):
            selected_chroma = None

        if (
            selected_chroma
            and selected_chroma >= target_skin_id
            and selected_chroma < target_skin_id + 100
        ):
            carrier_id = selected_chroma
            carrier_prefix = "chroma"

        if carrier_id == champion_id * 1000:
            return None

        return f"{carrier_prefix}_{carrier_id}"
    
    @staticmethod
    def _skin_matches_champion(skin_id: Optional[int], champion_id: Optional[int]) -> bool:
        if skin_id is None or champion_id is None:
            return True
        try:
            return int(skin_id) // 1000 == int(champion_id)
        except (TypeError, ValueError):
            return False

    def _effective_skin(self, name: str):
        ui_skin_id = self.state.last_hovered_skin_id
        historic_active = getattr(self.state, 'historic_mode_active', False)
        historic_skin_id = getattr(self.state, 'historic_skin_id', None)
        random_active = getattr(self.state, 'random_mode_active', False)
        random_skin_id = getattr(self.state, 'random_skin_id', None)
        selected_chroma_id = getattr(self.state, 'selected_chroma_id', None)

        effective_skin_id = None
        if historic_active and historic_skin_id is not None:
            try:
                from utils.core.historic import is_custom_mod_path
                if not is_custom_mod_path(historic_skin_id):
                    effective_skin_id = int(historic_skin_id)
            except (ValueError, TypeError):
                pass

        if effective_skin_id is None and random_active and random_skin_id is not None:
            try:
                effective_skin_id = int(random_skin_id)
            except (ValueError, TypeError):
                pass

        if effective_skin_id is None:
            effective_skin_id = ui_skin_id
            if selected_chroma_id and ui_skin_id:
                if selected_chroma_id > ui_skin_id and selected_chroma_id < ui_skin_id + 100:
                    effective_skin_id = selected_chroma_id
                    log.debug(f"[INJECT] Using selected chroma ID {selected_chroma_id} instead of base skin {ui_skin_id}")

        if effective_skin_id is None and name:
            try:
                if name.startswith("skin_") or name.startswith("chroma_"):
                    effective_skin_id = int(name.split("_", 1)[1])
            except (IndexError, ValueError):
                pass

        if ui_skin_id is None:
            ui_skin_id = effective_skin_id
        return effective_skin_id, ui_skin_id, historic_active, random_active

    def _saved_custom_mod(self, effective_skin_id, ui_skin_id) -> Optional[dict]:
        historic_custom_mod_path = None
        saved = None
        try:
            from injection.mods.storage import ModStorageService
            from utils.core.historic import (
                get_historic_skin_for_champion,
                is_custom_mod_path,
                get_custom_mod_path,
            )
            from utils.core.utilities import get_champion_id_from_skin_id

            champ_id = self.state.locked_champ_id or self.state.hovered_champ_id
            historic_value = get_historic_skin_for_champion(champ_id) if champ_id else None
            if historic_value and is_custom_mod_path(historic_value):
                historic_custom_mod_path = get_custom_mod_path(historic_value)

            if historic_custom_mod_path:
                mod_storage = ModStorageService()
                saved = mod_storage.saved_mod(historic_custom_mod_path)
                if saved is not None and (
                    saved.storage_id is None or get_champion_id_from_skin_id(saved.storage_id) != champ_id
                ):
                    saved = None

                current_skin_id = effective_skin_id or ui_skin_id
                historic_mode_active = getattr(
                    self.state, "historic_mode_active", False
                )
                if (
                    not historic_mode_active
                    and not self._targets_injected_skin(saved, current_skin_id)
                ):
                    log.info(
                        "[HISTORIC] Saved custom mod does not affect "
                        "current skin %s; historic auto-selection skipped",
                        current_skin_id,
                    )
                    historic_custom_mod_path = None
        except Exception as e:
            log.warning(f"[HISTORIC] Could not look up the saved custom mod: {e}")
            historic_custom_mod_path = None

        if not historic_custom_mod_path:
            return None
        try:
            from utils.core.historic import get_historic_target_for_champion

            if saved is None:
                log.warning(f"[HISTORIC] Saved custom mod not found in storage: {historic_custom_mod_path}")
                return None
            champion_id = get_champion_id_from_skin_id(saved.storage_id)

            target_skin_ids = self._get_entry_target_skin_ids(saved)
            current_skin_id = effective_skin_id or ui_skin_id
            target_skin_id = current_skin_id
            historic_target_skin_id = get_historic_target_for_champion(
                int(champion_id)
            )
            if historic_target_skin_id in target_skin_ids:
                target_skin_id = int(historic_target_skin_id)
            elif not (
                current_skin_id is not None
                and target_skin_ids & self._get_compatible_skin_ids(current_skin_id)
            ):
                target_skin_id = next(iter(sorted(target_skin_ids)), int(champion_id) * 1000)
            source = saved.source
            if not source.available:
                log.warning(f"[HISTORIC] Saved custom mod file not found (mod may have been deleted): {historic_custom_mod_path}")
                return None
            return {
                "skin_id": int(target_skin_id),
                "storage_skin_id": saved.storage_id,
                "target_skin_ids": sorted(target_skin_ids),
                "champion_id": champion_id,
                "mod_name": saved.name,
                "display_name": saved.display_name,
                "relative_path": saved.identity,
                "source": source,
            }
        except Exception as e:
            log.warning(f"[HISTORIC] Failed to auto-select saved custom mod: {e}")
            import traceback
            log.debug(f"[HISTORIC] Traceback: {traceback.format_exc()}")
            return None

    def _targets_injected_skin(self, saved, skin_id) -> bool:
        return bool(
            saved
            and skin_id is not None
            and self._get_entry_target_skin_ids(saved) & self._get_compatible_skin_ids(skin_id)
        )

    @staticmethod
    def _find_saved_mod(mod_storage, category: str, historic_path) -> Optional[dict]:
        mod = mod_storage.saved_mod(str(historic_path))
        if mod is None or mod.kind != category:
            return None
        return {"mod_name": mod.name, "relative_path": mod.identity, "source": mod.source}

    @staticmethod
    def _lazy_mod_storage() -> Callable[[], "ModStorageService"]:
        storage = []

        def get():
            if not storage:
                from injection.mods.storage import ModStorageService
                storage.append(ModStorageService())
            return storage[0]
        return get

    @staticmethod
    def _current_source(picked: dict, mod_storage: Callable[[], "ModStorageService"]) -> Optional[ModSource]:
        source = picked.get("source")
        relative_path = picked.get("relative_path")
        if not relative_path:
            return source
        try:
            saved = mod_storage().saved_mod(str(relative_path))
        except Exception as e:
            log.debug(f"[INJECT] Could not look up {relative_path} again, its pick's source is used: {e}")
            return source
        return saved.source if saved is not None else source

    @staticmethod
    def _other_mod_paths_per_category(historic_mods: dict) -> list:
        historic_paths, seen = [], set()
        for cat in ("ui", "voiceover", "loading_screen", "vfx", "sfx", "others"):
            v = historic_mods.get(cat)
            for path in v if isinstance(v, list) else [v] if isinstance(v, str) else []:
                key = str(path).replace("\\", "/").strip("/").lower()
                if key and key not in seen:
                    seen.add(key)
                    historic_paths.append(path)
        return historic_paths

    @staticmethod
    def _other_mod_category(mod_storage, historic_path) -> str:
        hp = str(historic_path).replace("\\", "/").lstrip("/")
        category_id = (hp.split("/", 1)[0] if "/" in hp else hp).strip().lower()
        allowed_categories = {
            mod_storage.CATEGORY_UI,
            mod_storage.CATEGORY_VOICEOVER,
            mod_storage.CATEGORY_LOADING_SCREEN,
            mod_storage.CATEGORY_VFX,
            mod_storage.CATEGORY_SFX,
            mod_storage.CATEGORY_OTHERS,
        }
        return category_id if category_id in allowed_categories else mod_storage.CATEGORY_OTHERS

    def trigger_injection(self, name: str, ticker_id: int, cname: str = ""):
        if not name:
            log.error("=" * LOG_SEPARATOR_WIDTH)
            log.error(f"INJECTION FAILED - NO SKIN ID AVAILABLE")
            log.error(f"   Loadout Timer: #{ticker_id}")
            log.error("=" * LOG_SEPARATOR_WIDTH)
            return
        
        locked_champ_id = self.state.locked_champ_id or self.state.hovered_champ_id
        selected_chroma_id = getattr(self.state, 'selected_chroma_id', None)
        effective_skin_id, ui_skin_id, historic_active, random_active = self._effective_skin(name)

        skin_to_validate = effective_skin_id if (historic_active or random_active) else ui_skin_id
        if not self._skin_matches_champion(skin_to_validate, locked_champ_id):
            self._warn_refusal_once("champion mismatch", skin_to_validate, locked_champ_id)
            return
        self.state.last_hover_written = True
        selected_custom_mod = getattr(self.state, 'selected_custom_mod', None)
        mod_name = None
        if selected_custom_mod:
            mod_name = selected_custom_mod.get("mod_name")
        
        mod_labels = []
        if mod_name:
            mod_target_skin = selected_custom_mod.get("skin_id", ui_skin_id) if selected_custom_mod else ui_skin_id
            mod_labels.append(f"{mod_name} (SKIN_{mod_target_skin})")
        else:
            mod_labels.append(name.upper())
        
        selected_map_mod = getattr(self.state, 'selected_map_mod', None)
        if selected_map_mod:
            map_name = selected_map_mod.get("mod_name", "Map")
            mod_labels.append(f"MAP: {map_name}")
        
        selected_font_mod = getattr(self.state, 'selected_font_mod', None)
        if selected_font_mod:
            font_name = selected_font_mod.get("mod_name", "Font")
            mod_labels.append(f"FONT: {font_name}")
        
        selected_announcer_mod = getattr(self.state, 'selected_announcer_mod', None)
        if selected_announcer_mod:
            announcer_name = selected_announcer_mod.get("mod_name", "Announcer")
            mod_labels.append(f"ANNOUNCER: {announcer_name}")
        
        selected_other_mods = getattr(self.state, 'selected_other_mods', None)
        if not selected_other_mods:
            selected_other_mod = getattr(self.state, 'selected_other_mod', None)
            if selected_other_mod:
                selected_other_mods = [selected_other_mod]
        
        if selected_other_mods:
            other_names = [mod.get("mod_name", "Other") for mod in selected_other_mods]
            mod_labels.append(f"OTHER: {', '.join(other_names)}")
        
        injection_label = " + ".join(mod_labels)
        
        log.info("=" * LOG_SEPARATOR_WIDTH)
        log.info(f"PREPARING INJECTION >>> {injection_label} <<<")
        log.info(f"   Loadout Timer: #{ticker_id}")
        log.info("=" * LOG_SEPARATOR_WIDTH)

        try:
            lcu_skin_id = self.state.selected_skin_id
            owned_skin_ids = self.state.owned_skin_ids
            
            if not selected_custom_mod:
                saved_custom_mod = self._saved_custom_mod(effective_skin_id, ui_skin_id)
                if saved_custom_mod:
                    self.state.selected_custom_mod = saved_custom_mod
                    selected_custom_mod = saved_custom_mod
                    log.info(
                        f"[HISTORIC] Auto-selected saved custom mod: {saved_custom_mod['mod_name']} "
                        f"(targets {saved_custom_mod['target_skin_ids']})"
                    )

            if self.injection_manager:
                try:
                    from utils.core.mod_historic import load_mod_historic
                    from injection.mods.storage import ModStorageService

                    mod_storage = ModStorageService()
                    historic_mods = load_mod_historic()

                    def auto_select_historic_mod(mod_type: str, category_attr: str):
                        if not self.injection_manager:
                            return

                        injector = self.injection_manager.injector
                        if not injector:
                            return

                        if mod_type == "other":
                            historic_paths = self._other_mod_paths_per_category(historic_mods)
                            if not historic_paths:
                                return

                            selected_other_mods = getattr(self.state, 'selected_other_mods', None)
                            if selected_other_mods and len(selected_other_mods) > 0:
                                return

                            valid_other_mods = []
                            for historic_path_item in historic_paths:
                                try:
                                    category_id = self._other_mod_category(mod_storage, historic_path_item)
                                    selected_mod = self._find_saved_mod(mod_storage, category_id, historic_path_item)
                                    if not selected_mod:
                                        log.debug(f"[HISTORIC] Historic other mod not found in storage: {historic_path_item}")
                                        continue

                                    if not selected_mod["source"].available:
                                        log.info(f"[HISTORIC] Historic other mod not available (deleted), ignoring: {selected_mod['relative_path']}")
                                        continue

                                    mod_dest = selected_mod["source"].put(injector.mods_dir)
                                    log.info(f"[HISTORIC] Prepared other mod: {mod_dest}")

                                    valid_other_mods.append(selected_mod)

                                    log.info(f"[HISTORIC] Auto-selected historic other mod: {selected_mod['mod_name']}")
                                except Exception as e:
                                    log.warning(f"[HISTORIC] Failed to auto-select historic other mod {historic_path_item}: {e}")
                                    import traceback
                                    log.debug(f"[HISTORIC] Traceback: {traceback.format_exc()}")

                            if valid_other_mods:
                                self.state.selected_other_mods = valid_other_mods
                                log.info(f"[HISTORIC] Auto-selected {len(valid_other_mods)} historic other mod(s)")

                            if len(valid_other_mods) != len(historic_paths):
                                try:
                                    from utils.core.mod_historic import write_historic_mod
                                    if valid_other_mods:
                                        valid_paths = [mod["relative_path"] for mod in valid_other_mods]
                                        write_historic_mod("other", valid_paths)
                                    else:
                                        from utils.core.mod_historic import clear_historic_mod
                                        clear_historic_mod("other")
                                except Exception as e:
                                    log.debug(f"[HISTORIC] Failed to update historic other mods: {e}")

                            return

                        historic_path = historic_mods.get(mod_type)
                        if not historic_path:
                            return

                        selected_attr = f'selected_{mod_type}_mod'
                        if getattr(self.state, selected_attr, None):
                            return

                        try:
                            selected_mod = self._find_saved_mod(
                                mod_storage, getattr(mod_storage, category_attr), historic_path
                            )
                            if not selected_mod:
                                log.debug(f"[HISTORIC] Historic {mod_type} mod not found in storage: {historic_path}")
                                return

                            if not selected_mod["source"].available:
                                log.info(f"[HISTORIC] Historic {mod_type} mod not available (deleted), ignoring: {selected_mod['relative_path']}")
                                try:
                                    from utils.core.mod_historic import clear_historic_mod
                                    clear_historic_mod(mod_type)
                                    log.debug(f"[HISTORIC] Cleared historic {mod_type} mod entry")
                                except Exception as e:
                                    log.debug(f"[HISTORIC] Failed to clear historic {mod_type} mod entry: {e}")
                                return

                            mod_dest = selected_mod["source"].put(injector.mods_dir)
                            log.info(f"[HISTORIC] Prepared {mod_type} mod: {mod_dest}")

                            setattr(self.state, selected_attr, selected_mod)

                            log.info(f"[HISTORIC] Auto-selected historic {mod_type} mod: {selected_mod['mod_name']}")
                        except Exception as e:
                            log.warning(f"[HISTORIC] Failed to auto-select historic {mod_type} mod: {e}")
                            import traceback
                            log.debug(f"[HISTORIC] Traceback: {traceback.format_exc()}")

                    auto_select_historic_mod("map", "CATEGORY_MAPS")
                    auto_select_historic_mod("font", "CATEGORY_FONTS")
                    auto_select_historic_mod("announcer", "CATEGORY_ANNOUNCERS")
                    auto_select_historic_mod("other", "CATEGORY_OTHERS")
                except Exception as e:
                    log.warning(f"[HISTORIC] Failed to auto-select historic mods: {e}")
                    import traceback
                    log.debug(f"[HISTORIC] Traceback: {traceback.format_exc()}")

            selected_map_mod = getattr(self.state, 'selected_map_mod', None)
            selected_font_mod = getattr(self.state, 'selected_font_mod', None)
            selected_announcer_mod = getattr(self.state, 'selected_announcer_mod', None)
            selected_other_mods = getattr(self.state, 'selected_other_mods', None)
            if not selected_other_mods:
                selected_other_mod = getattr(self.state, 'selected_other_mod', None)
                if selected_other_mod:
                    selected_other_mods = [selected_other_mod]
            
            has_custom_skin_mod = bool(selected_custom_mod)
            target_skin_id = selected_custom_mod.get("skin_id", effective_skin_id or ui_skin_id) if selected_custom_mod else (effective_skin_id or ui_skin_id)
            has_other_mods = selected_map_mod or selected_font_mod or selected_announcer_mod or (selected_other_mods and len(selected_other_mods) > 0)
            
            if has_custom_skin_mod:
                custom_mod_champion_id = (
                    selected_custom_mod.get("champion_id")
                    or self.state.locked_champ_id
                    or self.state.hovered_champ_id
                )
                target_is_owned = (
                    self._is_selectable_owned(effective_skin_id, owned_skin_ids)
                    or ui_skin_id in owned_skin_ids
                )

                if target_is_owned:
                    self._force_owned_skin(effective_skin_id)
                    log.info(
                        "[INJECT] Custom mod targets owned skin %s; "
                        "keeping the real owned skin and injecting the mod only",
                        effective_skin_id,
                    )
                    self._inject_custom_mod(
                        selected_custom_mod,
                        champion_name=cname,
                    )
                else:
                    carrier_name = self._get_custom_skin_carrier_name(
                        selected_custom_mod,
                        fallback_champion_id=custom_mod_champion_id,
                        selected_chroma_id=selected_chroma_id,
                    )

                    if carrier_name:
                        log.info(
                            "[INJECT] Custom mod targets unowned skin %s; "
                            "injecting carrier %s + custom mod",
                            target_skin_id,
                            carrier_name,
                        )
                        self._inject_custom_mod(
                            selected_custom_mod,
                            base_skin_name=carrier_name,
                            champion_name=cname,
                        )
                    else:
                        log.info(
                            "[INJECT] Custom mod targets the champion base skin %s; "
                            "injecting custom mod only",
                            target_skin_id,
                        )
                        self._inject_custom_mod(selected_custom_mod)
                return
            
            if has_other_mods and not has_custom_skin_mod:
                target_skin_id = effective_skin_id or ui_skin_id
                selected_mod_types = []
                if selected_map_mod:
                    selected_mod_types.append("Map")
                if selected_font_mod:
                    selected_mod_types.append("Font")
                if selected_announcer_mod:
                    selected_mod_types.append("Announcer")
                selected_other_mods = getattr(self.state, 'selected_other_mods', None)
                if not selected_other_mods:
                    selected_other_mod = getattr(self.state, 'selected_other_mod', None)
                    if selected_other_mod:
                        selected_other_mods = [selected_other_mod]
                if selected_other_mods and len(selected_other_mods) > 0:
                    selected_mod_types.append("Other")
                mod_types_str = "/".join(selected_mod_types) if selected_mod_types else "Map/Font/Announcer/Other"
                
                is_default = target_skin_id is not None and is_default_skin(target_skin_id)
                is_skin_owned = (
                    target_skin_id is not None and (
                        is_default
                        or self._is_selectable_owned(target_skin_id, owned_skin_ids)
                    )
                )
                base_skin_name_for_injection = None
                if not is_skin_owned and target_skin_id != 0 and not is_default:
                    base_skin_name_for_injection = name
                    log.info(f"[INJECT] {mod_types_str} mod(s) selected + unowned skin {target_skin_id}, injecting base skin ZIP + {mod_types_str.lower()} mod(s)")
                elif is_skin_owned and not is_default:
                    self._force_owned_skin(target_skin_id)
                    log.info(f"[INJECT] {mod_types_str} mod(s) selected + owned skin {target_skin_id}, forced owned skin and injecting {mod_types_str.lower()} mod(s)")
                else:
                    log.info(f"[INJECT] {mod_types_str} mod(s) selected, injecting them (skin: {name})")
                
                self._inject_other_mods(
                    target_skin_id,
                    self.state.locked_champ_id or self.state.hovered_champ_id,
                    base_skin_name=base_skin_name_for_injection,
                    champion_name=cname,
                )
                return
            
            historic_active = getattr(self.state, 'historic_mode_active', False)
            random_active = getattr(self.state, 'random_mode_active', False)
            is_default = effective_skin_id is not None and is_default_skin(effective_skin_id)
            if is_default and not historic_active and not random_active:
                log.info(f"[INJECT] skipping injection for default skin (skinId={effective_skin_id}) - no mods selected")
                champ_id = self.state.locked_champ_id or self.state.hovered_champ_id
                if champ_id:
                    from utils.core.historic import clear_historic_entry
                    clear_historic_entry(int(champ_id))
                    log.info(f"[HISTORIC] Cleared historic entry for champion {champ_id} (default skin played)")

            elif self._is_selectable_owned(effective_skin_id, owned_skin_ids) and not is_default:
                self._force_owned_skin(effective_skin_id)
                if self.injection_manager:
                    self.injection_manager.inject_skin_immediately(
                        name,
                        stop_callback=make_game_ended_callback(self.state),
                        champion_name=cname,
                        champion_id=self.state.locked_champ_id or self.state.hovered_champ_id,
                    )

            elif (
                ui_skin_id in owned_skin_ids
                and ui_skin_id < effective_skin_id < ui_skin_id + 100
                and not is_default
            ):
                self._force_owned_skin(effective_skin_id)
                if self.injection_manager:
                    self.injection_manager.inject_skin_immediately(
                        name,
                        stop_callback=make_game_ended_callback(self.state),
                        champion_name=cname,
                        champion_id=self.state.locked_champ_id or self.state.hovered_champ_id,
                    )

            elif self.injection_manager:
                self._inject_unowned_skin(name, cname)
        
        except Exception as e:
            log.warning(f"[loadout #{ticker_id}] injection setup failed: {e}")

    def _force_owned_skin(self, skin_id: int):
        log.info(f"[INJECT] User owns this skin/chroma (skinId={skin_id}), forcing selection via LCU")
        
        champ_id = self.state.locked_champ_id or self.state.hovered_champ_id
        if champ_id and self.lcu:
            target_skin_id = skin_id
            log.info(f"[INJECT] Forcing owned skin/chroma (skinId={target_skin_id})")
            
            forced_successfully = False
            
            try:
                sess = self.lcu.session or {}
                actions = sess.get("actions") or []
                my_cell = self.state.local_cell_id
                
                action_found = False
                is_action_completed = False
                
                for rnd in actions:
                    for act in rnd:
                        if act.get("actorCellId") == my_cell and act.get("type") == "pick":
                            action_id = act.get("id")
                            is_action_completed = act.get("completed", False)
                            action_found = True
                            
                            if not is_action_completed:
                                if action_id is not None:
                                    if self.lcu.set_selected_skin(action_id, target_skin_id):
                                        log.info(f"[INJECT] Owned skin/chroma forced via action")
                                        forced_successfully = True
                                    else:
                                        log.debug(f"[INJECT] Action-based approach failed")
                            break
                    if action_found:
                        break
                
                if not forced_successfully:
                    if self.lcu.set_my_selection_skin(target_skin_id):
                        log.info(f"[INJECT] Owned skin/chroma forced via my-selection")
                        forced_successfully = True
                    else:
                        log.warning(f"[INJECT] Failed to force owned skin/chroma")
                
                if forced_successfully:
                    if not getattr(self.state, 'random_mode_active', False):
                        time.sleep(BASE_SKIN_VERIFICATION_WAIT_S)
                        verify_sess = self.lcu.session or {}
                        verify_team = verify_sess.get("myTeam") or []
                        for player in verify_team:
                            if player.get("cellId") == my_cell:
                                current_skin = player.get("selectedSkinId")
                                if current_skin == target_skin_id:
                                    log.info(f"[INJECT] Owned skin/chroma verified: {current_skin}")
                                else:
                                    log.warning(f"[INJECT] Verification failed: {current_skin} != {target_skin_id}")
                                break
                    else:
                        log.info(f"[INJECT] Skipping verification wait in random mode")
            
            except Exception as e:
                log.warning(f"[INJECT] Error forcing owned skin/chroma: {e}")
    
    def _inject_unowned_skin(self, name: str, cname: str):
        try:
            champ_id = self.state.locked_champ_id or self.state.hovered_champ_id
            if champ_id:
                base_skin_id = champ_id * 1000
                
                actual_lcu_skin_id = None
                try:
                    sess = self.lcu.session or {}
                    my_team = sess.get("myTeam") or []
                    my_cell = self.state.local_cell_id
                    for player in my_team:
                        if player.get("cellId") == my_cell:
                            actual_lcu_skin_id = player.get("selectedSkinId")
                            if actual_lcu_skin_id is not None:
                                actual_lcu_skin_id = int(actual_lcu_skin_id)
                            break
                except Exception as e:
                    log.debug(f"[INJECT] Failed to read actual LCU skin ID: {e}")
                
                if actual_lcu_skin_id is None or actual_lcu_skin_id != base_skin_id:
                    self._force_base_skin(base_skin_id)
            
            game_ended_callback = make_game_ended_callback(self.state)
            
            log.info(f"[INJECT] Starting injection: {name}")
            
            champ_id_for_history = self.state.locked_champ_id

            def run_injection():
                try:
                    if not self.lcu.ok:
                        log.warning(f"[INJECT] LCU not available, skipping injection")
                        return
                    
                    success = self.injection_manager.inject_skin_immediately(
                        name,
                        stop_callback=game_ended_callback,
                        champion_name=cname,
                        champion_id=self.state.locked_champ_id
                    )
                    
                    if getattr(self.state, 'random_mode_active', False):
                        self.state.random_skin_name = None
                        self.state.random_skin_id = None
                        self.state.random_mode_active = False
                        log.info("[RANDOM] Random mode cleared after injection")
                    
                    if success:
                        try:
                            injected_id = None
                            if isinstance(name, str) and '_' in name:
                                parts = name.split('_', 1)
                                if len(parts) == 2 and parts[1].isdigit():
                                    injected_id = int(parts[1])
                            champ_id = champ_id_for_history
                            if champ_id is not None and injected_id is not None:
                                from utils.core.historic import write_historic_entry
                                write_historic_entry(int(champ_id), int(injected_id))
                                log.info(f"[HISTORIC] Stored last injected ID {injected_id} for champion {champ_id}")
                        except Exception as e:
                            log.debug(f"[HISTORIC] Failed to store historic entry: {e}")
                        
                        try:
                            from utils.core.mod_historic import get_historic_mod, clear_historic_mod
                            from injection.mods.storage import ModStorageService
                            
                            mod_storage = ModStorageService()
                            mods_root = mod_storage.mods_root
                            
                            def mod_file_exists(relative_path: str) -> bool:
                                try:
                                    full_path = mods_root / relative_path.replace("/", "\\")
                                    return find_saved_mod(mods_root, relative_path) is not None or full_path.exists()
                                except Exception as e:
                                    log.warning(f"[INJECT] Could not check mod file {relative_path}: {e}")
                                    return False
                            
                            historic_map_path = get_historic_mod("map")
                            if historic_map_path and not mod_file_exists(historic_map_path):
                                clear_historic_mod("map")
                                log.info(f"[MOD_HISTORIC] Cleaned missing map mod from historic: {historic_map_path}")
                            
                            historic_font_path = get_historic_mod("font")
                            if historic_font_path and not mod_file_exists(historic_font_path):
                                clear_historic_mod("font")
                                log.info(f"[MOD_HISTORIC] Cleaned missing font mod from historic: {historic_font_path}")
                            
                            historic_announcer_path = get_historic_mod("announcer")
                            if historic_announcer_path and not mod_file_exists(historic_announcer_path):
                                clear_historic_mod("announcer")
                                log.info(f"[MOD_HISTORIC] Cleaned missing announcer mod from historic: {historic_announcer_path}")
                            
                            historic_other_paths = get_historic_mod("other")
                            if historic_other_paths:
                                if isinstance(historic_other_paths, str):
                                    historic_other_paths = [historic_other_paths]
                                elif not isinstance(historic_other_paths, list):
                                    historic_other_paths = []
                                
                                cleaned_paths = [path for path in historic_other_paths if mod_file_exists(path)]
                                
                                if len(cleaned_paths) != len(historic_other_paths):
                                    from utils.core.mod_historic import write_historic_mod
                                    if cleaned_paths:
                                        write_historic_mod("other", cleaned_paths)
                                        removed_count = len(historic_other_paths) - len(cleaned_paths)
                                        log.info(f"[MOD_HISTORIC] Cleaned {removed_count} missing other mod(s) from historic")
                                    else:
                                        clear_historic_mod("other")
                                        log.info(f"[MOD_HISTORIC] Cleared historic other mods (all were missing)")
                        except Exception as e:
                            log.debug(f"[MOD_HISTORIC] Failed to clean up missing mods from historic: {e}")
                        
                        log.info("=" * LOG_SEPARATOR_WIDTH)
                        log.info(f"INJECTION COMPLETED >>> {name.upper()} <<<")
                        log.info(f"   Verify in-game - timing determines if skin appears")
                        log.info("=" * LOG_SEPARATOR_WIDTH)
                    else:
                        log.error("=" * LOG_SEPARATOR_WIDTH)
                        log.error(f"INJECTION FAILED >>> {name.upper()} <<<")
                        log.error("=" * LOG_SEPARATOR_WIDTH)
                        log.error(f"[INJECT] Skin will likely NOT appear in-game")
                    
                    try:
                        from ui.core.user_interface import get_user_interface
                        user_interface = get_user_interface(self.state, self.skin_scraper)
                        user_interface.request_ui_destruction()
                        log_action(log, "UI destruction requested after injection completion", "")
                    except Exception as e:
                        log.warning(f"[INJECT] Failed to request UI destruction after injection: {e}")
                except Exception as e:
                    log.error(f"[INJECT] injection thread error: {e}")
            
            injection_thread = threading.Thread(target=run_injection, daemon=True, name="InjectionThread")
            injection_thread.start()

        except Exception as e:
            log.error(f"[INJECT] injection error: {e}")

    def _force_base_skin(self, base_skin_id: int):
        log.info(f"[INJECT] Forcing base skin (skinId={base_skin_id})")

        self.state.ui_skin_thread._broadcast_skip_base_skin()

        try:
            from ui.core.user_interface import get_user_interface
            user_interface = get_user_interface(self.state, self.skin_scraper)
            if user_interface.is_ui_initialized():
                user_interface._schedule_hide_all_on_main_thread()
                log.info("[INJECT] UI hiding scheduled - base skin forced for injection")
        except Exception as e:
            log.warning(f"[INJECT] Failed to schedule UI hide: {e}")
            import traceback
            log.warning(f"[INJECT] UI hide traceback: {traceback.format_exc()}")
        
        base_skin_set_successfully = False
        t_force0 = time.perf_counter()
        
        try:
            sess = self.lcu.session or {}
            actions = sess.get("actions") or []
            my_cell = self.state.local_cell_id

            _start_skin_tracking(base_skin_id)

            action_found = False
            is_action_completed = False
            
            for rnd in actions:
                for act in rnd:
                    if act.get("actorCellId") == my_cell and act.get("type") == "pick":
                        action_id = act.get("id")
                        is_action_completed = act.get("completed", False)
                        action_found = True
                        
                        if not is_action_completed:
                            if action_id is not None:
                                if self.lcu.set_selected_skin(action_id, base_skin_id):
                                    log.info(f"[INJECT] Base skin forced via action")
                                    base_skin_set_successfully = True
                                else:
                                    log.debug(f"[INJECT] Action-based approach failed")
                        break
                if action_found:
                    break
            
            if not base_skin_set_successfully:
                if self.lcu.set_my_selection_skin(base_skin_id):
                    log.info(f"[INJECT] Base skin forced via my-selection")
                    base_skin_set_successfully = True
                else:
                    log.warning(f"[INJECT] Failed to force base skin")

            dt_force_s = None
            threshold_s = None
            if base_skin_set_successfully:
                try:
                    if self.injection_manager is not None:
                        threshold_s = float(getattr(self.injection_manager, "injection_threshold", 0.0))
                    else:
                        from config import INJECTION_THRESHOLD_DEFAULT_S
                        threshold_s = INJECTION_THRESHOLD_DEFAULT_S

                    dt_force_s = float(time.perf_counter() - t_force0)
                    log.info(f"[INJECT] Base skin force time: {dt_force_s:.3f}s (threshold: {threshold_s:.3f}s)")
                except Exception as e:
                    log.warning("[INJECT] Could not log the base skin force time: %s", e, exc_info=True)
            
            if base_skin_set_successfully:
                if not getattr(self.state, 'random_mode_active', False):
                    time.sleep(BASE_SKIN_VERIFICATION_WAIT_S)
                    verify_sess = self.lcu.session or {}
                    verify_team = verify_sess.get("myTeam") or []
                    for player in verify_team:
                        if player.get("cellId") == my_cell:
                            current_skin = player.get("selectedSkinId")
                            if current_skin != base_skin_id:
                                log.warning(f"[INJECT] Base skin verification failed: {current_skin} != {base_skin_id}")
                                try:
                                    from injection.config.base_skin_tracker import get_stats as _get_skin_stats
                                    stats = _get_skin_stats()
                                    rec_ms = stats.get("recommended_threshold_ms")
                                    hint = "Retry your skin selection. If it keeps happening, choose the skin a few seconds earlier."
                                    if rec_ms is not None and not (
                                        isinstance(threshold_s, (int, float)) and rec_ms <= threshold_s * 1000
                                    ):
                                        hint = (
                                            f"Based on your history, base skin confirmation takes up to "
                                            f"{stats.get('p90_ms', '?')}ms (p90). "
                                            f"Recommended threshold: {rec_ms}ms ({rec_ms / 1000:.2f}s). "
                                            f"Choose the skin a few seconds earlier."
                                        )
                                    elif isinstance(dt_force_s, (int, float)) and isinstance(threshold_s, (int, float)):
                                        hint = (
                                            f"Base skin force time: {float(dt_force_s):.3f}s, "
                                            f"injection threshold: {float(threshold_s):.3f}s. "
                                            f"Choose the skin a few seconds earlier, then retry."
                                        )
                                    report_issue(
                                        "BASE_SKIN_VERIFY_FAILED",
                                        "warning",
                                        "Base skin verification failed (selected skin may not apply).",
                                        hint=hint,
                                        details={
                                            "expected_skin_id": str(base_skin_id),
                                            "actual_skin_id": str(current_skin),
                                        },
                                        dedupe_window_s=60.0,
                                    )
                                except Exception as e:
                                    log.debug("[INJECT] Could not report base skin verification issue: %s", e)
                            else:
                                log.info(f"[INJECT] Base skin verified: {current_skin}")
                                _on_skin_confirmed(current_skin)
                            break
                else:
                    log.info(f"[INJECT] Skipping base skin verification wait in random mode")
            else:
                _cancel_skin_tracking()
                log.warning(f"[INJECT] Failed to force base skin - injection may fail")
        
        except Exception as e:
            _cancel_skin_tracking()
            log.error(f"[INJECT] Error forcing base skin: {e}")
            import traceback
            log.error(f"[INJECT] Traceback: {traceback.format_exc()}")
    
    def _inject_custom_mod(self, custom_mod: dict, base_skin_name: Optional[str] = None, champion_name: str = ""):
        self._inject_mods(
            custom_mod, custom_mod.get("skin_id"), custom_mod.get("champion_id"), base_skin_name, champion_name
        )

    def _inject_other_mods(self, skin_id, champion_id, base_skin_name: Optional[str] = None, champion_name: str = ""):
        self._inject_mods(None, skin_id, champion_id, base_skin_name, champion_name)

    def _inject_mods(self, custom_mod: Optional[dict], skin_id, champion_id, base_skin_name: Optional[str],
                     champion_name: str):
        self._run_mod_injection(custom_mod, skin_id, champion_id, base_skin_name, champion_name)

    def _run_mod_injection(self, custom_mod: Optional[dict], skin_id, champion_id,
                           base_skin_name: Optional[str] = None, champion_name: str = ""):
        try:
            if not self.injection_manager:
                log.error("[INJECT] Cannot inject custom mod - injection manager not available")
                return
            
            injector = self.injection_manager.injector
            if not injector:
                log.error("[INJECT] Cannot inject custom mod - injector not available")
                return
            
            champion_id = champion_id or self.state.locked_champ_id or self.state.hovered_champ_id
            
            injector._clean_mods_dir()

            mod_folder_names = []
            mod_names_list = []
            injected_sources = []
            missing_map_mod_path = None
            missing_font_mod_path = None
            missing_announcer_mod_path = None
            missing_other_mod_paths = []
            carrier_mod_folder_name = None
            
            if base_skin_name:
                log.info(f"[INJECT] Extracting skin carrier archive: {base_skin_name}")
                try:
                    zp = injector._resolve_zip(
                        base_skin_name,
                        skin_name=base_skin_name,
                        champion_name=champion_name,
                        champion_id=champion_id
                    )
                    if not zp or not zp.exists():
                        log.error(
                            "[INJECT] Required skin carrier archive not found: %s",
                            base_skin_name,
                        )
                        return

                    force_champion_id = self.state.locked_champ_id or self.state.hovered_champ_id
                    if force_champion_id:
                        self._force_base_skin(force_champion_id * 1000)

                    base_mod_folder = injector._link_archive(zp)
                    if not base_mod_folder or not (
                        base_mod_folder.exists() or is_junction(base_mod_folder)
                    ):
                        log.error(
                            "[INJECT] Required skin carrier archive could not be linked: %s",
                            base_skin_name,
                        )
                        return

                    carrier_mod_folder_name = base_mod_folder.name
                    mod_folder_names.append(carrier_mod_folder_name)
                    mod_names_list.append(f"Skin Carrier ({base_skin_name})")
                    log.info(
                        "[INJECT] Skin carrier archive linked: %s",
                        carrier_mod_folder_name,
                    )
                except Exception as e:
                    log.error(f"[INJECT] Error linking skin carrier archive: {e}")
                    import traceback
                    log.debug(f"[INJECT] Traceback: {traceback.format_exc()}")
                    return
            
            custom_source = custom_mod.get("source") if custom_mod else None
            custom_folder = None

            def needs_refresh(source) -> bool:
                path = getattr(source, "path", None)
                try:
                    return path is not None and injector.backend.needs_refresh(path) is True
                except Exception:
                    return False

            if custom_source is not None and needs_refresh(custom_source):
                log.warning(f"[INJECT] {custom_mod.get('mod_name') or 'The custom mod'} needs a refresh for this "
                            "game version: not applied")
                custom_source = None
            if custom_source is not None:
                mod_path = custom_mod.get("relative_path")
                log.info(f"[INJECT] Preparing custom mod: {mod_path}")
                try:
                    custom_folder = custom_source.put(injector.mods_dir)
                    if custom_folder is None:
                        log.error(f"[INJECT] Custom mod not available (deleted): {mod_path}")
                        return
                    injected_sources.append(custom_source)
                    at = (mod_folder_names.index(carrier_mod_folder_name)
                          if carrier_mod_folder_name in mod_folder_names else len(mod_folder_names))
                    mod_folder_names.insert(at, custom_folder)
                    mod_names_list.insert(at, custom_mod.get("mod_name") or "Custom Mod")
                    log.info(f"[INJECT] Custom skin mod ready: {custom_folder}")
                except Exception as e:
                    log.error(f"[INJECT] Error re-extracting custom mod: {e}")
                    import traceback
                    log.debug(f"[INJECT] Traceback: {traceback.format_exc()}")
                    return
            else:
                log.info(f"[INJECT] No custom skin mod selected, injecting base skin + map/font/announcer/other mods only")
            
            mod_storage = self._lazy_mod_storage()

            def re_extract_mod(mod_dict, mod_type_name):
                mod = self._current_source(mod_dict, mod_storage) if mod_dict else None
                if mod is None:
                    return None
                if needs_refresh(mod):
                    log.warning(f"[INJECT] {mod_type_name} mod {mod_dict.get('mod_name') or ''} needs a refresh "
                                "for this game version: not applied")
                    return None
                try:
                    folder = mod.put(injector.mods_dir)
                    if folder is None:
                        log.info(f"[INJECT] {mod_type_name} mod not available (deleted), ignoring: {mod_dict.get('relative_path')}")
                        return None
                    injected_sources.append(mod)
                    log.info(f"[INJECT] {mod_type_name} mod ready: {folder}")
                    return folder
                except Exception as e:
                    log.error(f"[INJECT] Error re-extracting {mod_type_name} mod: {e}")
                    import traceback
                    log.debug(f"[INJECT] Traceback: {traceback.format_exc()}")
                    return None
            
            selected_map_mod = getattr(self.state, 'selected_map_mod', None)
            if selected_map_mod:
                map_mod_folder = re_extract_mod(selected_map_mod, "Map")
                if map_mod_folder:
                    mod_folder_names.append(map_mod_folder)
                    mod_names_list.append(selected_map_mod.get("mod_name", "Map"))
                    log.info(f"[INJECT] Including map mod: {selected_map_mod.get('mod_name')}")
                else:
                    relative_path = selected_map_mod.get("relative_path")
                    if relative_path:
                        missing_map_mod_path = relative_path
                    log.info(f"[INJECT] Map mod not found (may have been deleted), ignoring: {selected_map_mod.get('mod_name', 'Unknown')}")
                    self.state.selected_map_mod = None
            
            selected_font_mod = getattr(self.state, 'selected_font_mod', None)
            if selected_font_mod:
                font_mod_folder = re_extract_mod(selected_font_mod, "Font")
                if font_mod_folder:
                    mod_folder_names.append(font_mod_folder)
                    mod_names_list.append(selected_font_mod.get("mod_name", "Font"))
                    log.info(f"[INJECT] Including font mod: {selected_font_mod.get('mod_name')}")
                else:
                    relative_path = selected_font_mod.get("relative_path")
                    if relative_path:
                        missing_font_mod_path = relative_path
                    log.info(f"[INJECT] Font mod not found (may have been deleted), ignoring: {selected_font_mod.get('mod_name', 'Unknown')}")
                    self.state.selected_font_mod = None
            
            selected_announcer_mod = getattr(self.state, 'selected_announcer_mod', None)
            if selected_announcer_mod:
                announcer_mod_folder = re_extract_mod(selected_announcer_mod, "Announcer")
                if announcer_mod_folder:
                    mod_folder_names.append(announcer_mod_folder)
                    mod_names_list.append(selected_announcer_mod.get("mod_name", "Announcer"))
                    log.info(f"[INJECT] Including announcer mod: {selected_announcer_mod.get('mod_name')}")
                else:
                    relative_path = selected_announcer_mod.get("relative_path")
                    if relative_path:
                        missing_announcer_mod_path = relative_path
                    log.info(f"[INJECT] Announcer mod not found (may have been deleted), ignoring: {selected_announcer_mod.get('mod_name', 'Unknown')}")
                    self.state.selected_announcer_mod = None
            
            selected_other_mods = getattr(self.state, 'selected_other_mods', None)
            if not selected_other_mods:
                selected_other_mod = getattr(self.state, 'selected_other_mod', None)
                if selected_other_mod:
                    selected_other_mods = [selected_other_mod]
            
            if selected_other_mods:
                valid_other_mods = []
                for selected_other_mod in selected_other_mods:
                    other_mod_folder = re_extract_mod(selected_other_mod, "Other")
                    if other_mod_folder:
                        mod_folder_names.append(other_mod_folder)
                        mod_names_list.append(selected_other_mod.get("mod_name", "Other"))
                        valid_other_mods.append(selected_other_mod)
                        log.info(f"[INJECT] Including other mod: {selected_other_mod.get('mod_name')}")
                    else:
                        relative_path = selected_other_mod.get("relative_path")
                        if relative_path:
                            missing_other_mod_paths.append(relative_path)
                        log.info(f"[INJECT] Other mod not found (may have been deleted), ignoring: {selected_other_mod.get('mod_name', 'Unknown')}")
                
                if len(valid_other_mods) != len(selected_other_mods):
                    if valid_other_mods:
                        self.state.selected_other_mods = valid_other_mods
                    else:
                        self.state.selected_other_mods = []
                        if hasattr(self.state, 'selected_other_mod'):
                            self.state.selected_other_mod = None
            
            if not mod_folder_names:
                log.warning("[INJECT] No mods available to inject (skin, map, font, announcer, or other)")
                return

            log.info(f"[INJECT] Injecting mods: {', '.join(mod_names_list)}" + (f" for skin {skin_id}" if skin_id else ""))


            game_ended_callback = make_game_ended_callback(self.state)
            
            result = injector._apply(
                mod_folder_names,
                timeout=120,
                stop_callback=game_ended_callback,
            )
            
            try:
                from utils.core.mod_historic import get_historic_mod, write_historic_mod, clear_historic_mod
                
                def normalize_path(p):
                    return str(p).replace("\\", "/").lower()
                
                if missing_map_mod_path:
                    historic_map_path = get_historic_mod("map")
                    if historic_map_path and normalize_path(historic_map_path) == normalize_path(missing_map_mod_path):
                        clear_historic_mod("map")
                        log.info(f"[MOD_HISTORIC] Cleaned missing map mod from historic: {missing_map_mod_path}")
                
                if missing_font_mod_path:
                    historic_font_path = get_historic_mod("font")
                    if historic_font_path and normalize_path(historic_font_path) == normalize_path(missing_font_mod_path):
                        clear_historic_mod("font")
                        log.info(f"[MOD_HISTORIC] Cleaned missing font mod from historic: {missing_font_mod_path}")
                
                if missing_announcer_mod_path:
                    historic_announcer_path = get_historic_mod("announcer")
                    if historic_announcer_path and normalize_path(historic_announcer_path) == normalize_path(missing_announcer_mod_path):
                        clear_historic_mod("announcer")
                        log.info(f"[MOD_HISTORIC] Cleaned missing announcer mod from historic: {missing_announcer_mod_path}")
                
                if missing_other_mod_paths:
                    historic_other_paths = get_historic_mod("other")
                    if historic_other_paths:
                        if isinstance(historic_other_paths, str):
                            historic_other_paths = [historic_other_paths]
                        elif not isinstance(historic_other_paths, list):
                            historic_other_paths = []
                        
                        normalized_missing = [normalize_path(p) for p in missing_other_mod_paths]
                        
                        cleaned_paths = [
                            path for path in historic_other_paths
                            if normalize_path(path) not in normalized_missing
                        ]
                        
                        if len(cleaned_paths) != len(historic_other_paths):
                            if cleaned_paths:
                                write_historic_mod("other", cleaned_paths)
                                removed_count = len(historic_other_paths) - len(cleaned_paths)
                                log.info(f"[MOD_HISTORIC] Cleaned {removed_count} missing other mod(s) from historic")
                            else:
                                clear_historic_mod("other")
                                log.info(f"[MOD_HISTORIC] Cleared historic other mods (all were missing)")
            except Exception as e:
                log.debug(f"[MOD_HISTORIC] Failed to clean up missing mods from historic: {e}")
                import traceback
                log.debug(f"[MOD_HISTORIC] Traceback: {traceback.format_exc()}")
            
            if result == 0:
                log.info("=" * LOG_SEPARATOR_WIDTH)
                injection_label = " + ".join([m.upper() for m in mod_names_list])
                log.info(f"CUSTOM MOD INJECTION COMPLETED >>> {injection_label} <<<")
                log.info(f"   Verify in-game - timing determines if mod appears")
                log.info("=" * LOG_SEPARATOR_WIDTH)
                
                try:
                    from utils.core.mod_historic import write_historic_mod
                    from utils.core.historic import write_historic_entry, write_historic_target
                    
                    selected_custom_mod = getattr(self.state, 'selected_custom_mod', None)
                    if selected_custom_mod and selected_custom_mod.get("relative_path"):
                        champion_id = selected_custom_mod.get("champion_id") or self.state.locked_champ_id or self.state.hovered_champ_id
                        if champion_id:
                            custom_mod_path = f"path:{selected_custom_mod['relative_path']}"
                            write_historic_entry(int(champion_id), custom_mod_path)
                            target_skin_id = selected_custom_mod.get("skin_id")
                            if target_skin_id:
                                write_historic_target(int(champion_id), int(target_skin_id))
                            log.debug(f"[HISTORIC] Stored custom mod path for champion {champion_id}: {selected_custom_mod['relative_path']}")
                    elif base_skin_name:
                        try:
                            injected_id = None
                            if isinstance(base_skin_name, str) and '_' in base_skin_name:
                                parts = base_skin_name.split('_', 1)
                                if len(parts) == 2 and parts[1].isdigit():
                                    injected_id = int(parts[1])
                            
                            champion_id = self.state.locked_champ_id or self.state.hovered_champ_id
                            if champion_id is not None and injected_id is not None:
                                write_historic_entry(int(champion_id), int(injected_id))
                                log.info(f"[HISTORIC] Stored last injected ID {injected_id} for champion {champion_id}")
                        except Exception as e:
                            log.debug(f"[HISTORIC] Failed to store base skin entry: {e}")
                    
                    selected_map_mod = getattr(self.state, 'selected_map_mod', None)
                    if selected_map_mod and selected_map_mod.get("relative_path"):
                        from utils.core.mod_historic import write_historic_map_mod
                        on_map = selected_map_mod.get("map") or getattr(self.state, "current_map_id", None) or 11
                        write_historic_map_mod(on_map, selected_map_mod["relative_path"])
                        log.debug(f"[MOD_HISTORIC] Stored map mod (map {on_map}): {selected_map_mod['relative_path']}")
                    
                    selected_font_mod = getattr(self.state, 'selected_font_mod', None)
                    if selected_font_mod and selected_font_mod.get("relative_path"):
                        write_historic_mod("font", selected_font_mod["relative_path"])
                        log.debug(f"[MOD_HISTORIC] Stored font mod: {selected_font_mod['relative_path']}")
                    
                    selected_announcer_mod = getattr(self.state, 'selected_announcer_mod', None)
                    if selected_announcer_mod and selected_announcer_mod.get("relative_path"):
                        write_historic_mod("announcer", selected_announcer_mod["relative_path"])
                        log.debug(f"[MOD_HISTORIC] Stored announcer mod: {selected_announcer_mod['relative_path']}")
                    
                    selected_other_mods = getattr(self.state, 'selected_other_mods', None)
                    if not selected_other_mods:
                        selected_other_mod = getattr(self.state, 'selected_other_mod', None)
                        if selected_other_mod:
                            selected_other_mods = [selected_other_mod]
                    if selected_other_mods and len(selected_other_mods) > 0:
                        other_mod_paths = [mod.get("relative_path") for mod in selected_other_mods if mod.get("relative_path")]
                        if other_mod_paths:
                            write_historic_mod("other", other_mod_paths)
                            log.debug(f"[MOD_HISTORIC] Stored {len(other_mod_paths)} other mod(s): {', '.join(other_mod_paths)}")
                except Exception as e:
                    log.debug(f"[MOD_HISTORIC] Failed to store mod selections: {e}")
                
            else:
                log.error("=" * LOG_SEPARATOR_WIDTH)
                injection_label = " + ".join([m.upper() for m in mod_names_list])
                log.error(f"CUSTOM MOD INJECTION FAILED >>> {injection_label} <<<")
                log.error("=" * LOG_SEPARATOR_WIDTH)
                log.error(f"[INJECT] Mods will likely NOT appear in-game")
        
        except Exception as e:
            log.error(f"[INJECT] Error injecting custom mod: {e}")
            import traceback
            log.error(f"[INJECT] Traceback: {traceback.format_exc()}")
