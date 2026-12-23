import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, List, Optional, TypedDict

if TYPE_CHECKING:
    from injection.mods.mod_source import ModSource


class SelectedCustomMod(TypedDict, total=False):
    skin_id: int
    storage_skin_id: int
    target_skin_ids: List[int]
    champion_id: Optional[int]
    mod_name: str
    display_name: Optional[str]
    relative_path: str
    source: "ModSource"


_SELECTION_FIELDS = frozenset({
    "last_hovered_skin_id", "locked_champ_id", "selected_custom_mod", "selected_map_mod",
    "selected_font_mod", "selected_announcer_mod", "selected_other_mods",
    "selected_map_mods",
    "current_map_id",
})

DEFAULT_MAP_ID = 11


@dataclass
class SharedState:
    def __setattr__(self, name, value):
        changed = name in _SELECTION_FIELDS and self.__dict__.get(name, None) != value
        object.__setattr__(self, name, value)
        if name == "selected_map_mod":
            picks = dict(self.__dict__.get("selected_map_mods") or {})
            on_map = (value.get("map") if isinstance(value, dict) else None) or \
                self.__dict__.get("current_map_id") or DEFAULT_MAP_ID
            if value is None:
                picks.pop(on_map, None)
            else:
                picks[on_map] = value
            if picks != (self.__dict__.get("selected_map_mods") or {}):
                object.__setattr__(self, "selected_map_mods", picks)
                object.__setattr__(self, "selected_map_mod",
                                   picks.get(self.__dict__.get("current_map_id") or DEFAULT_MAP_ID))
        elif name in ("current_map_id", "selected_map_mods"):
            picks = self.__dict__.get("selected_map_mods") or {}
            object.__setattr__(self, "selected_map_mod",
                               picks.get(self.__dict__.get("current_map_id") or DEFAULT_MAP_ID))
        if changed:
            listener = self.__dict__.get("selection_listener")
            if listener is not None:
                try:
                    listener(name)
                except Exception:
                    pass

    selection_listener: Optional[Callable[[str], None]] = field(default=None, repr=False, compare=False)
    phase: Optional[str] = None
    hovered_champ_id: Optional[int] = None
    locked_champ_id: Optional[int] = None
    locked_champ_timestamp: float = 0.0
    last_hovered_skin_key: Optional[str] = None
    last_hovered_skin_id: Optional[int] = None
    last_hovered_skin_slug: Optional[str] = None
    selected_skin_id: Optional[int] = None
    owned_skin_ids: set = field(default_factory=set)
    processed_action_ids: set = field(default_factory=set)
    stop: bool = False
    players_visible: int = 0
    locks_by_cell: dict[int, int] = field(default_factory=dict)
    all_locked_announced: bool = False
    local_cell_id: Optional[int] = None
    
    loadout_countdown_active: bool = False
    loadout_t0: float = 0.0
    loadout_left0_ms: int = 0
    last_remain_ms: int = 0
    last_hover_written: bool = False
    timer_lock: threading.Lock = field(default_factory=threading.Lock)
    ticker_seq: int = 0
    current_ticker: int = 0
    
    
    skin_write_ms: int = 2000
    injection_completed: bool = False
    inject_batch: Optional[str] = None
    
    selected_chroma_id: Optional[int] = None
    selected_form_path: Optional[str] = None
    pending_chroma_selection: bool = False
    
    reset_skin_notification: bool = False
    chroma_panel_open: bool = False

    champ_select_reset_done: bool = False
    reset_last_locked: bool = False
    champ_select_generation: int = 0
    
    current_language: Optional[str] = None
    current_locale: Optional[str] = None
    
    current_game_mode: Optional[str] = None
    current_map_id: Optional[int] = None
    current_queue_id: Optional[int] = None
    chroma_panel_skin_name: Optional[str] = None
    is_swiftplay_mode: bool = False

    swiftplay_skin_tracking: dict = field(default_factory=dict)
    swiftplay_extracted_mods: list = field(default_factory=list)
    swiftplay_lock: threading.Lock = field(default_factory=threading.Lock)
    
    ui_last_text: Optional[str] = None
    ui_skin_id: Optional[int] = None
    ui_last_text_champion_id: Optional[int] = None
    ui_last_text_generation: int = -1
    ui_last_text_timestamp: float = 0.0
    
    random_skin_name: Optional[str] = None
    random_skin_id: Optional[int] = None
    random_mode_active: bool = False

    historic_mode_active: bool = False
    historic_skin_id: Optional[int] = None
    historic_first_detection_done: bool = False
    
    ui_skin_thread = None
    
    champion_exchange_triggered = False
    
    own_champion_locked: bool = False
    
    selected_custom_mod: Optional[SelectedCustomMod] = None
    selected_map_mods: dict = field(default_factory=dict, repr=False)
