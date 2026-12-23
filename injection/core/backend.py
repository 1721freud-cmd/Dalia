from __future__ import annotations

import ctypes
import logging
import os
import shutil
import sys
import threading
import time
import zipfile
from ctypes import wintypes
from pathlib import Path
from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, List, Optional, Set, Tuple

from config import GAME_EXECUTABLE_NAMES
from utils.core.issue_reporter import report_issue
from utils.core.logging import get_logger
from utils.core.paths import get_user_data_dir

from ..wadalign.build import BuildCancelled, GameFilesPatched, Patch, PatchBuilder, shared_game_index
from ..wadalign.patch import PatchError, PatchRecordLost, PatchStore, WadLocked
from ..wadalign.wad import cached_toc

log = get_logger()

SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF
WAIT_FAILED = 0xFFFFFFFF
ERROR_INVALID_PARAMETER = 87

_FILES_LOCK = threading.RLock()


def state_dir() -> Path:
    return get_user_data_dir() / "wadalign"


def plan_dir() -> Path:
    return state_dir() / "plans"


def stored_mods() -> List[Path]:
    root = get_user_data_dir() / "mods"
    if not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in (".fantome", ".zip", ".modpkg") and p.is_file())


@dataclass
class KeptPlacement:
    placed: bool
    kept: bool
    left_out: List[str]
    seconds: float


class _LeftOutNotes(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.thread = threading.get_ident()
        self.lines: List[str] = []

    def emit(self, record):
        if record.thread == self.thread:
            text = record.getMessage()
            if "left out" in text.lower() or "not supported yet" in text:
                self.lines.append(text.split("] ", 1)[-1])


def place_and_keep(final_dir: Path, package: Path, map_id: Optional[int] = None,
                   cancelled: Optional[Callable[[], bool]] = None) -> KeptPlacement:
    from ..wadalign.plans import package_keys, shared_plans

    t0 = time.perf_counter()
    map_id = map_id or 11
    plans = shared_plans(plan_dir(), final_dir)
    index = shared_game_index(final_dir, index_dir())
    global_wad = str(final_dir / "Global.wad.client")

    def place(on_map: int) -> Tuple[bool, bool, bool]:
        builder = PatchBuilder(final_dir, on_map, cache_dir=None, index_dir=index_dir(),
                               cancelled=cancelled, plan_dir=plan_dir())
        placed = builder.add(package)
        keys = package_keys(package, on_map)
        kept = any(plans.is_current(key, index.toc_id) for key in keys)
        if keys and not kept:
            from ..wadalign.mods import package_wads

            own = {wad for wad in map(builder.game_wad, package_wads(package)) if wad} or {global_wad}
            plans.mark_done(keys[0], {wad: index.toc_id(wad) for wad in own})
        return placed, kept, builder.map_dependent

    notes = _LeftOutNotes()
    log.addHandler(notes)
    try:
        placed, kept, per_map = place(map_id)
    finally:
        log.removeHandler(notes)
    if per_map:
        for other in game_maps(final_dir):
            if other != map_id and not planned_for(plans, index, package, other):
                place(other)
    return KeptPlacement(placed, kept, notes.lines, time.perf_counter() - t0)


def place_around_selected(final_dir: Path, package: Path, selected_for: Callable[[int], List[Path]],
                          cancelled: Optional[Callable[[], bool]] = None,
                          maps: Optional[List[int]] = None) -> None:
    package = Path(package)
    for map_id in (maps if maps is not None else game_maps(final_dir)):
        def builder() -> PatchBuilder:
            return PatchBuilder(final_dir, map_id, cache_dir=None, index_dir=index_dir(),
                                cancelled=cancelled, plan_dir=plan_dir())
        first = builder()
        if not first.is_champion_package(package):
            return
        try:
            wanted = [Path(p) for p in selected_for(map_id)]
        except Exception as e:
            log.debug(f"[BACKEND] Could not read the mods selected for map {map_id}: {e}")
            continue
        base = [p for p in wanted if p != package and is_package(p) and not first.is_champion_package(p)]
        if not base or not any(first.add_base(base)):
            continue
        first.patch()
        around = builder()
        around.add_base(base)
        around.reserve_map_bin()
        if around.add(package):
            around.patch()


def planned_for(plans, index, package: Path, map_id: int) -> bool:
    from ..wadalign.plans import package_keys

    return any(plans.is_current(key, index.toc_id) for key in package_keys(package, map_id))


def planned_everywhere(plans, index, package: Path, final_dir: Path) -> bool:
    from ..wadalign.plans import package_key

    any_map = package_key(package, None)
    if any_map and plans.is_current(any_map, index.toc_id):
        return True
    return all(planned_for(plans, index, package, map_id) for map_id in game_maps(final_dir) or [11])


def prepare_game(game_dir: Optional[Path], status: Callable[[str, Optional[int]], None]) -> None:
    final = Path(game_dir) / "DATA" / "FINAL" if game_dir else None
    if final is None or not (final / "Global.wad.client").is_file():
        return
    if PatchStore(state_dir()).applied() or _game_may_run():
        return
    index = shared_game_index(final, index_dir())
    index.warm(progress=lambda done, total: status(
        f"Indexing the game's files ({done}/{total})…", 100 * done // max(total, 1)))


def game_maps(final_dir: Path) -> List[int]:
    maps = set()
    try:
        for wad in (Path(final_dir) / "Maps" / "Shipping").glob("*.wad.client"):
            name = wad.name.lower()
            number = name[3:].split(".", 1)[0] if name.startswith("map") else ""
            if number.isdigit() and int(number) != 22:
                maps.add(int(number))
    except OSError:
        pass
    return sorted(maps)


def add_all(builder: PatchBuilder, packages: List[Path]) -> List[int]:
    base = [i for i, package in enumerate(packages) if not builder.is_champion_package(package)]
    shared = set(base)
    placed = [i for i, ok in zip(base, builder.add_base([packages[i] for i in base])) if ok]
    builder.reserve_map_bin()
    placed += [i for i in range(len(packages)) if i not in shared and builder.add(packages[i])]
    return sorted(placed)


def add_kept(builder: PatchBuilder, packages: List[Path], only_champions: bool = False) -> Tuple[List[int], int]:
    from ..wadalign.plans import package_key

    champions = [i for i, package in enumerate(packages) if builder.is_champion_package(package)]
    placed = [i for i in champions if builder.add_kept(packages[i])]
    if (champions and not placed) or only_champions:
        return placed, len(placed)
    held = len(placed)
    others = sorted((i for i in range(len(packages)) if i not in champions),
                    key=lambda i: (package_key(packages[i], None) or "", i))
    placed += [i for i in others if builder.add_kept(packages[i])]
    return sorted(placed), held


def index_dir() -> Path:
    return state_dir() / "index"


def _files_busy() -> bool:
    if not _FILES_LOCK.acquire(blocking=False):
        return True
    _FILES_LOCK.release()
    return False


ProcessId = Tuple[int, float]


def _process_id(pid: int) -> Optional[ProcessId]:
    import psutil

    try:
        return pid, psutil.Process(pid).create_time()
    except Exception:
        return None


def _game_pids(leftovers: FrozenSet[ProcessId] = frozenset()) -> Optional[List[int]]:
    from utils.system.process_list import running_processes

    names = {n.lower() for n in GAME_EXECUTABLE_NAMES}
    try:
        pids = [pid for pid, exe in running_processes() if exe.lower() in names]
    except OSError as e:
        log.warning(f"[BACKEND] Cannot list the running processes: {e}")
        return None
    if leftovers:
        pids = [pid for pid in pids if _process_id(pid) not in leftovers]
    return pids


THRESHOLD_SWITCH_INTERVAL_S = 0.0005

GAME_CHECK_EVERY_S = 0.05


class _GameCheck:
    def __init__(self, leftovers: FrozenSet[ProcessId] = frozenset()):
        self._at = 0.0
        self._runs: Optional[bool] = None
        self._leftovers = leftovers

    def may_run(self) -> bool:
        if self._runs is not True and (self._runs is None or time.monotonic() - self._at >= GAME_CHECK_EVERY_S):
            self._runs = _game_may_run(self._leftovers)
            self._at = time.monotonic()
        return bool(self._runs)


@dataclass
class _Prepared:
    key: Tuple
    patch: Patch
    placed: List[int]
    champions: int = 0


def _packages_key(packages: List[Path], map_id: Optional[int]) -> Optional[Tuple]:
    ids = []
    for package in packages:
        try:
            st = os.stat(package)
        except OSError:
            return None
        ids.append((st.st_size, st.st_mtime_ns, st.st_ino))
    return map_id, tuple(ids)


def _game_may_run(leftovers: FrozenSet[ProcessId] = frozenset()) -> bool:
    pids = _game_pids(leftovers)
    return pids is None or bool(pids)


def _wait_for_exit(pids: List[int]) -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    for pid in pids:
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            error = ctypes.get_last_error()
            if error == ERROR_INVALID_PARAMETER:
                continue
            log.warning(f"[BACKEND] Cannot wait for the game (PID {pid}) to exit: Windows error {error}")
            return False
        try:
            if kernel32.WaitForSingleObject(handle, INFINITE) == WAIT_FAILED:
                log.warning(f"[BACKEND] Waiting for the game (PID {pid}) failed: Windows error {ctypes.get_last_error()}")
                return False
        finally:
            kernel32.CloseHandle(handle)
    return True


def _report_leftover_game(error: Exception) -> None:
    report_issue(
        "INJECTION_OLD_GAME_RUNNING",
        "warning",
        "Injection failed: a game from earlier is still running in the background.",
        details={"error": str(error)},
        hint="Close League of Legends.exe in Task Manager (or restart the PC), then play again.",
    )


def _report_repair(error: Exception) -> None:
    report_issue(
        "GAME_FILES_NEED_REPAIR",
        "error",
        "League's files could not be restored: repair the game.",
        details={"error": str(error)},
        hint="Riot Client > League of Legends > settings > Repair.",
    )


def _restore(store: PatchStore, final_dir: Optional[Path] = None) -> bool:
    with _FILES_LOCK:
        try:
            if store.restore(final_dir=final_dir):
                return True
            log.warning("[BACKEND] Some game files could not be restored yet: retried at the next restore")
        except PatchRecordLost as e:
            log.error(f"[BACKEND] Could not restore the game's files: {e}")
            _report_repair(e)
            return True
        except Exception as e:
            log.error(f"[BACKEND] Restoring the game's files failed: {e}", exc_info=True)
        return False


def _restore_after_exit(store: PatchStore, pids: List[int], final_dir: Optional[Path] = None,
                        leftovers: FrozenSet[ProcessId] = frozenset()) -> None:
    while pids:
        if not _wait_for_exit(pids):
            log.warning("[BACKEND] The skin is taken out at the next lobby, game or Dalia start instead")
            return
        pids = _game_pids(leftovers) or []
    if _restore(store, final_dir):
        log.info("[BACKEND] The game's files are back to their own")


def is_package(path) -> bool:
    from utils.core.modpkg import is_modpkg

    path = Path(path)
    return path.is_file() and (zipfile.is_zipfile(path) or is_modpkg(path))


def _packages(mods_dir: Path, mod_names: List[str]) -> List[Path]:
    packages = []
    for name in mod_names:
        path = Path(mods_dir) / name
        if is_package(path):
            packages.append(path)
        else:
            log.info(f"[BACKEND] {name} is not a .fantome, .zip or .modpkg package: not applied (not supported yet)")
    return packages


class WadAlignBackend:
    def __init__(self, game_dir: Optional[Path] = None,
                 map_id_source: Optional[Callable[[], Optional[int]]] = None):
        self.game_dir = Path(game_dir) if game_dir else None
        self.map_id_source = map_id_source or (lambda: None)
        self.store = PatchStore(state_dir())
        self.last_injection_timing: Optional[dict] = None
        self._closing = False
        self._exit_watch: Optional[threading.Thread] = None
        self._exit_watch_pids: List[int] = []
        self._games_seen: Set[ProcessId] = set()
        self._leftovers_told: FrozenSet[ProcessId] = frozenset()
        self._prepared: Optional[_Prepared] = None
        self._ready_parts: List[_Prepared] = []
        self._prepare_wanted: Optional[Callable[[], List[Path]]] = None
        self._prepare_finishes = False
        self._prepare_wake = threading.Condition()
        self._prepare_worker: Optional[threading.Thread] = None
        self._prepare_cancel = threading.Event()
        self._prepare_superseded = threading.Event()
        self._prepare_hurry = threading.Event()
        self._preparing_key: Optional[Tuple] = None
        self._planning: Optional[threading.Thread] = None
        self._plan_queue: List[Path] = []
        self._plan_lock = threading.Lock()
        self._base_wanted: Optional[Callable[[int], List[Path]]] = None
        self._base_done: set = set()
        self._refresh_memo: Dict[Tuple, bool] = {}
        if self.final_dir is not None:
            threading.Thread(target=self._warm_up, daemon=True, name="WadAlignWarmUp").start()

    @property
    def final_dir(self) -> Optional[Path]:
        return self.game_dir / "DATA" / "FINAL" if self.game_dir else None

    def _warm_up(self) -> None:
        try:
            cached_toc(str(self.final_dir / "Global.wad.client"))
        except (OSError, ValueError) as e:
            log.debug(f"[BACKEND] Could not read Global.wad.client's table yet: {e}")
        self.warm_index()

    def warm_index(self) -> None:
        if self.final_dir is None or self._closing:
            return

        def run() -> None:
            try:
                if self.store.applied() or _game_may_run():
                    return
                shared_game_index(self.final_dir, index_dir()).warm(
                    lambda: self._closing or _files_busy() or self.store.applied())
            except Exception as e:
                log.debug(f"[BACKEND] Indexing the game's objects stopped: {e}")

        threading.Thread(target=run, daemon=True, name="WadAlignIndex").start()


    def apply_mods(
        self,
        mods_dir: Path,
        mod_names: List[str],
        *,
        stop_callback=None,
        timeout: int = 120,
    ) -> bool:
        interval = sys.getswitchinterval()
        sys.setswitchinterval(min(interval, THRESHOLD_SWITCH_INTERVAL_S))
        try:
            return self._apply_mods(mods_dir, mod_names, stop_callback)
        finally:
            sys.setswitchinterval(interval)

    def _apply_mods(self, mods_dir: Path, mod_names: List[str], stop_callback) -> bool:
        t0 = time.perf_counter()
        self.last_injection_timing = None
        if self.final_dir is None:
            log.error("[BACKEND] The game folder is not known: nothing applied")
            return False
        packages = _packages(mods_dir, mod_names)
        if not packages:
            return False

        leftovers = self.leftover_games()
        game = _GameCheck(leftovers)

        def cancelled() -> bool:
            try:
                if self._closing or (stop_callback is not None and stop_callback()):
                    return True
            except Exception:
                pass
            return game.may_run()

        wanted_key = _packages_key(packages, self.map_id_source())
        ready = self._prepared is not None and self._prepared.key == wanted_key
        if self._preparing_key is None or self._preparing_key != wanted_key:
            self._prepare_cancel.set()
        elif not ready and self._best_ready_part(packages)[0] is not None:
            self._prepare_hurry.set()
        with _FILES_LOCK:
            self._prepare_cancel.clear()
            self._prepare_hurry.clear()
            if self._closing:
                log.info("[BACKEND] Dalia is closing: nothing applied")
                return False
            if game.may_run():
                log.warning("[BACKEND] The game is already running (or may be): its files cannot be changed now")
                report_issue(
                    "INJECTION_GAME_RUNNING",
                    "warning",
                    "Injection failed: the game had already started.",
                    hint="Retry next game. If it keeps happening, choose the skin a few seconds earlier.",
                )
                return False
            try:
                if not self.store.restore(lock_timeout=5.0, cancelled=stop_callback, final_dir=self.final_dir):
                    log.error("[BACKEND] A patch from an earlier game could not be taken out: nothing applied")
                    return False
            except PatchRecordLost as e:
                log.error(f"[BACKEND] The earlier patch's record was lost: {e}")
            except WadLocked as e:
                log.error(f"[BACKEND] Could not take an earlier patch out: {e}")
                if leftovers:
                    _report_leftover_game(e)
                return False
            except Exception as e:
                log.error(f"[BACKEND] Could not take an earlier patch out: {e}", exc_info=True)
                return False

            t_build = time.perf_counter()
            patch = self._take_prepared(packages)
            if patch is None:
                patch, missing = self._take_ready_part(packages)
                if patch is not None:
                    log.warning(f"[BACKEND] The selection was not ready in time: applying {', '.join(patch.skins)}; "
                                f"not in this game: {', '.join(missing)}")
            self._ready_parts = []
            if patch is None:
                patch, missing = self._build_from_kept(packages)
                if patch is not None and missing:
                    log.warning(f"[BACKEND] The selection was not ready in time: applying {', '.join(patch.skins)}; "
                                f"not in this game: {', '.join(missing)}")
            if patch is None:
                patch = self._build(packages)
                if patch is None:
                    return False
            t_apply = time.perf_counter()
            if cancelled():
                log.warning("[BACKEND] The game started (or the injection was stopped) during the build: "
                            "nothing applied")
                return False
            try:
                try:
                    self.store.apply(patch, lock_timeout=5.0, cancelled=cancelled)
                except PatchError as e:
                    if not patch.prepared or cancelled():
                        raise
                    log.info(f"[BACKEND] The patch built ahead no longer fits ({e}): building it again")
                    patch = self._build(packages)
                    if patch is None:
                        return False
                    self.store.apply(patch, lock_timeout=5.0, cancelled=cancelled)
            except WadLocked as e:
                log.error(f"[BACKEND] {e}: nothing applied")
                if leftovers:
                    _report_leftover_game(e)
                    return False
                report_issue(
                    "INJECTION_FILES_LOCKED",
                    "warning",
                    "Injection failed: a game file was in use by another program.",
                    details={"error": str(e)},
                    hint="An antivirus scanning League's files can cause this: add League's folder to its exclusions.",
                )
                return False
            except PatchError as e:
                log.error(f"[BACKEND] Could not apply the patch: {e}")
                return False
            except Exception as e:
                log.error(f"[BACKEND] Applying the patch failed: {e}", exc_info=True)
                return False
            t_end = time.perf_counter()
        self.last_injection_timing = {
            "build_duration": t_apply - t_build,
            "apply_duration": t_end - t_apply,
            "total_duration": t_end - t0,
        }
        built = "built ahead" if patch.prepared else f"build {t_apply - t_build:.2f}s"
        log.info(f"[BACKEND] Applied {', '.join(patch.skins)}: {patch.size:,} B in {len(patch.wads)} WAD(s) "
                 f"({built}, write {(t_end - t_apply) * 1000:.0f} ms, {(t_end - t0) * 1000:.0f} ms in all)")
        return True

    def _build_from_kept(self, packages: List[Path]) -> Tuple[Optional[Patch], List[str]]:
        try:
            def builder() -> PatchBuilder:
                return PatchBuilder(self.final_dir, self.map_id_source(), cache_dir=None, index_dir=index_dir(),
                                    plan_dir=plan_dir())
            whole = builder()
            whole.kept_only = True
            placed = add_all(whole, packages)
            if len(placed) < len(packages):
                whole = builder()
                placed, _held = add_kept(whole, packages)
            if not placed or not whole.skins:
                return None, []
            patch = whole.patch()
            patch.skins = [packages[i].name for i in placed]
            return patch, [p.name for i, p in enumerate(packages) if i not in placed]
        except Exception as e:
            log.debug(f"[BACKEND] Could not build from the kept placements: {e}")
            return None, []

    def _build(self, packages: List[Path]) -> Optional[Patch]:
        try:
            builder = PatchBuilder(self.final_dir, self.map_id_source(), cache_dir=None, index_dir=index_dir(),
                                   plan_dir=plan_dir())
            add_all(builder, packages)
            if not builder.skins:
                log.error("[BACKEND] None of the skins can be applied to this game")
                return None
            return builder.patch()
        except GameFilesPatched as e:
            log.error(f"[BACKEND] {e}: nothing applied, the game's files need a repair")
            _report_repair(e)
        except Exception as e:
            log.error(f"[BACKEND] Could not build the patch: {e}", exc_info=True)
        return None


    def prepare(self, packages: Callable[[], List[Path]]) -> None:
        with self._prepare_wake:
            self._prepare_wanted = packages
            preparing = self._preparing_key
            if preparing is not None:
                try:
                    wanted = [Path(p) for p in packages() if is_package(p)]
                    key = _packages_key(wanted, self.map_id_source())
                except Exception:
                    key = None
                if key == preparing:
                    self._prepare_superseded.clear()
                else:
                    fewer = (key is not None and key[0] == preparing[0] and set(key[1]) <= set(preparing[1]))
                    self._prepare_finishes = fewer and (self._prepare_finishes or not self._prepare_superseded.is_set())
                    self._prepare_superseded.set()
            self._prepare_wake.notify()
            if self._prepare_worker is None:
                self._prepare_worker = threading.Thread(target=self._prepare_loop, daemon=True,
                                                        name="WadAlignPrepare")
                self._prepare_worker.start()

    def _prepare_loop(self) -> None:
        while True:
            with self._prepare_wake:
                while self._prepare_wanted is None and not self._closing:
                    self._prepare_wake.wait()
                if self._closing:
                    return
                wanted, self._prepare_wanted = self._prepare_wanted, None
            try:
                self._prepare_now(list(wanted()))
            except Exception as e:
                log.debug(f"[BACKEND] Building ahead failed: {e}")

    def _prepare_now(self, packages: List[Path]) -> None:
        packages = [Path(p) for p in packages if is_package(p)]
        if self.final_dir is None or not packages:
            return
        key = _packages_key(packages, self.map_id_source())
        if key is None or (self._prepared is not None and self._prepared.key == key):
            return
        t0 = time.perf_counter()
        with _FILES_LOCK:
            if self.store.applied() and not self._closing:
                self._restore_past_leftovers()
            if self._closing or self.store.applied():
                return
            with self._prepare_wake:
                if self._prepare_wanted is None:
                    self._prepare_superseded.clear()
                    self._prepare_finishes = False

            def builder_now() -> PatchBuilder:
                return PatchBuilder(
                    self.final_dir, key[0], cache_dir=None, index_dir=index_dir(), plan_dir=plan_dir(),
                    cancelled=lambda: self._prepare_cancel.is_set() or (
                        self._prepare_hurry.is_set() and not reading_back) or (
                        self._prepare_superseded.is_set() and not (placing_anew and self._prepare_finishes)))

            def superseded() -> None:
                if self._prepare_superseded.is_set():
                    raise BuildCancelled()
            placing_anew = False
            reading_back = True
            builder = builder_now()
            self._preparing_key = key
            try:
                builder.kept_only = True
                placed = add_all(builder, packages)
                builder.kept_only = False
                if len(placed) < len(packages):
                    reading_back = False
                    builder.check()
                    self._prepare_floor(packages, key, builder)
                    superseded()
                    builder = builder_now()
                    placing_anew = True
                    placed = add_all(builder, packages)
                    placing_anew = False
                    superseded()
                if not placed:
                    return
                patch = builder.patch()
                if not self._prepare_cancel.is_set():
                    self.store.keep_originals(patch)
                if self._prepared is not None:
                    self._keep_ready_part(self._prepared)
                self._prepared = _Prepared(key, patch, placed, sum(
                    1 for i in placed if builder.is_champion_package(packages[i])))
            except BuildCancelled:
                why = "the selection changed" if self._prepare_superseded.is_set() else "the injection goes now"
                log.info(f"[BACKEND] Building ahead stopped after {time.perf_counter() - t0:.2f}s: {why}")
                return
            finally:
                self._preparing_key = None
        log.info(f"[BACKEND] Built ahead: {', '.join(packages[i].name for i in placed)} "
                 f"in {time.perf_counter() - t0:.2f}s")

    def plan(self, packages: List[Path]) -> None:
        if self.final_dir is None or self._closing:
            return
        with self._plan_lock:
            self._plan_queue += [Path(p) for p in packages if Path(p) not in self._plan_queue]
            self._start_planning()

    def plan_base(self, packages: Callable[[int], List[Path]], start: bool = True) -> None:
        if self.final_dir is None or self._closing:
            return
        with self._plan_lock:
            self._base_wanted = packages
            if start:
                self._start_planning()

    def _start_planning(self) -> None:
        if self._planning is not None and self._planning.is_alive():
            return
        self._planning = threading.Thread(target=self._plan_loop, daemon=True, name="WadAlignPlan")
        self._planning.start()

    def _plan_bases(self, busy: Callable[[], bool]) -> None:
        with self._plan_lock:
            wanted_for = self._base_wanted
        if wanted_for is None:
            return
        current = self.map_id_source() or 11
        for map_id in sorted(game_maps(self.final_dir), key=lambda m: (m != current, m)):
            if busy():
                return
            try:
                wanted = [Path(p) for p in wanted_for(map_id)]
            except Exception as e:
                log.debug(f"[BACKEND] Could not read the mods selected for map {map_id}: {e}")
                continue
            if not wanted:
                continue
            done_key = _packages_key(wanted, map_id)
            if done_key is None or done_key in self._base_done:
                continue
            t0 = time.perf_counter()
            try:
                def builder() -> PatchBuilder:
                    return PatchBuilder(self.final_dir, map_id, cache_dir=None, index_dir=index_dir(),
                                        cancelled=busy, plan_dir=plan_dir())
                first = builder()
                base = [p for p in wanted if is_package(p) and not first.is_champion_package(p)]
                if base and any(first.add_base(base)):
                    first.patch()
                    for left_out in base if len(base) > 1 else []:
                        if busy():
                            return
                        without = builder()
                        if any(without.add_base([p for p in base if p != left_out])):
                            without.patch()
                self._base_done.add(done_key)
            except (BuildCancelled, GameFilesPatched):
                return
            except Exception as e:
                log.debug(f"[BACKEND] Could not prepare the selected mods for map {map_id}: {e}")
                continue
            if time.perf_counter() - t0 > 0.5:
                log.info(f"[BACKEND] Prepared the selected mods for map {map_id} in {time.perf_counter() - t0:.1f}s")

    def _plan_loop(self) -> None:
        from ..wadalign.plans import shared_plans

        plans = shared_plans(plan_dir(), self.final_dir)
        done, t0 = 0, time.perf_counter()

        def busy() -> bool:
            return self._closing or _files_busy() or self.store.applied() or self._prepare_wanted is not None
        while True:
            with self._plan_lock:
                if not self._plan_queue:
                    break
                package = self._plan_queue.pop(0)
            if busy():
                with self._plan_lock:
                    self._plan_queue.insert(0, package)
                break
            map_id = self.map_id_source() or 11
            index = shared_game_index(self.final_dir, index_dir())
            if not is_package(package) or planned_everywhere(plans, index, package, self.final_dir):
                continue
            try:
                place_and_keep(self.final_dir, package, map_id, busy)
                self._refresh_memo.clear()
                done += 1
            except BuildCancelled:
                with self._plan_lock:
                    self._plan_queue.insert(0, package)
                break
            except Exception as e:
                log.debug(f"[BACKEND] Could not plan {package.name}: {e}")
        if done:
            log.info(f"[BACKEND] Kept the placement of {done} mod(s) in {time.perf_counter() - t0:.1f}s")
        with self._plan_lock:
            pending = bool(self._plan_queue)
        if not pending:
            self._plan_bases(busy)

    def needs_refresh(self, package: Path) -> bool:
        package = Path(package)
        if self.final_dir is None:
            return False
        try:
            st = package.stat()
        except OSError:
            return False
        memo = (str(package), st.st_size, st.st_mtime_ns)
        if memo not in self._refresh_memo:
            from ..wadalign.plans import shared_plans

            try:
                self._refresh_memo[memo] = is_package(package) and not planned_everywhere(
                    shared_plans(plan_dir(), self.final_dir), shared_game_index(self.final_dir, index_dir()),
                    package, self.final_dir)
            except Exception as e:
                log.debug(f"[BACKEND] Could not check {package.name}'s placement: {e}")
                return False
        return self._refresh_memo[memo]

    def place_now(self, package: Path, progress: Optional[Callable[[str], None]] = None) -> Optional[KeptPlacement]:
        if self.final_dir is None or not is_package(package):
            return None
        self._refresh_memo.clear()
        if self.store.applied() or _game_may_run() or _files_busy():
            self.plan([Path(package)])
            return None
        if progress is not None:
            progress(f"Preparing {Path(package).stem}…")
        def busy() -> bool:
            return self._closing or _files_busy() or self.store.applied()

        try:
            result = place_and_keep(self.final_dir, Path(package), self.map_id_source(), busy)
        except BuildCancelled:
            self.plan([Path(package)])
            return None
        with self._plan_lock:
            selected_for = self._base_wanted
        if selected_for is not None and result.placed:
            current = self.map_id_source() or 11
            try:
                t0 = time.perf_counter()
                place_around_selected(self.final_dir, Path(package), selected_for, busy, [current])
                result.seconds += time.perf_counter() - t0
            except (BuildCancelled, GameFilesPatched):
                pass
            except Exception as e:
                log.debug(f"[BACKEND] Could not place {Path(package).name} around the selected mods: {e}")

            def other_maps() -> None:
                try:
                    place_around_selected(
                        self.final_dir, Path(package), selected_for,
                        lambda: busy() or self._prepare_wanted is not None,
                        [m for m in game_maps(self.final_dir) if m != current])
                except (BuildCancelled, GameFilesPatched):
                    pass
                except Exception as e:
                    log.debug(f"[BACKEND] Could not place {Path(package).name} for the other maps: {e}")

            threading.Thread(target=other_maps, daemon=True, name="WadAlignOtherMaps").start()
        log.info(f"[BACKEND] Prepared {Path(package).name} in {result.seconds:.1f}s"
                 + (f", {len(result.left_out)} note(s)" if result.left_out else ""))
        return result

    def _keep_ready_part(self, prepared: _Prepared) -> None:
        self._ready_parts = [p for p in self._ready_parts if p.key != prepared.key][-4:] + [prepared]

    def _prepare_floor(self, packages: List[Path], key: Tuple, selection: PatchBuilder) -> None:
        champions = [p for p in packages if selection.is_champion_package(p)]
        if not champions or len(champions) == len(packages):
            return

        def ready(part_key: Tuple) -> bool:
            return any(p.key == part_key for p in self._ready_parts)

        def builder() -> PatchBuilder:
            return PatchBuilder(self.final_dir, key[0], cache_dir=None, index_dir=index_dir(),
                                cancelled=selection.cancelled, plan_dir=plan_dir())
        skin_key, floor_key = (key[0], key[1], "skin"), (key[0], key[1], "floor")
        if not ready(skin_key):
            alone = builder()
            placed, held = add_kept(alone, packages, only_champions=True)
            if not placed:
                return
            patch = alone.patch()
            self.store.keep_originals(patch)
            self._keep_ready_part(_Prepared(skin_key, patch, placed, held))
        if not ready(floor_key):
            beside = builder()
            placed, held = add_kept(beside, packages)
            if len(placed) > held:
                patch = beside.patch()
                self.store.keep_originals(patch)
                self._keep_ready_part(_Prepared(floor_key, patch, placed, held))

    def _best_ready_part(self, packages: List[Path]) -> Tuple[Optional[_Prepared], List[Tuple], Dict]:
        key = _packages_key(packages, self.map_id_source())
        if key is None:
            return None, [], {}
        names = {pid: packages[i].name for i, pid in enumerate(key[1])}
        best, best_ids, best_rank = None, [], (False, 0)
        for candidate in list(self._ready_parts) + ([self._prepared] if self._prepared is not None else []):
            ids = [candidate.key[1][i] for i in candidate.placed]
            rank = (candidate.champions > 0, len(ids))
            if candidate.key[0] == key[0] and ids and all(pid in names for pid in ids) and rank > best_rank:
                best, best_ids, best_rank = candidate, ids, rank
        return best, best_ids, names

    def _take_ready_part(self, packages: List[Path]) -> Tuple[Optional[Patch], List[str]]:
        best, best_ids, names = self._best_ready_part(packages)
        if best is None:
            return None, []
        self._ready_parts = [p for p in self._ready_parts if p is not best]
        if self._prepared is best:
            self._prepared = None
        patch = best.patch
        patch.skins = [names[pid] for pid in best_ids]
        patch.prepared = True
        return patch, [name for pid, name in names.items() if pid not in best_ids]

    def _take_prepared(self, packages: List[Path]) -> Optional[Patch]:
        prepared, self._prepared = self._prepared, None
        if prepared is None:
            return None
        if prepared.key != _packages_key(packages, self.map_id_source()):
            self._keep_ready_part(prepared)
            return None
        patch = prepared.patch
        patch.skins = [packages[i].name for i in prepared.placed]
        patch.prepared = True
        return patch


    def restore(self) -> None:
        with _FILES_LOCK:
            if not self.store.applied():
                return
            pids = _game_pids()
            if not pids:
                if _restore(self.store, self.final_dir):
                    log.info("[BACKEND] The game's files are back to their own")
                    self.warm_index()
                return
            if self._exit_watch is not None and self._exit_watch.is_alive():
                return
            log.info("[BACKEND] The game still runs: the skin is taken out when it exits")
            self._exit_watch = threading.Thread(target=_restore_after_exit,
                                                args=(self.store, pids, self.final_dir),
                                                daemon=True, name="WadAlignRestoreAfterGame")
            self._exit_watch.start()

    def watch_game(self) -> None:
        with _FILES_LOCK:
            if not self.store.applied():
                return
            leftovers = self.leftover_games()
            pids = _game_pids(leftovers)
            if not pids:
                return
            if (self._exit_watch is not None and self._exit_watch.is_alive()
                    and set(self._exit_watch_pids) & set(pids)):
                return
            ids = [i for i in map(_process_id, pids) if i is not None]
            self._games_seen.update(ids)
            log.info("[BACKEND] The game runs: its files are restored when it exits")
            self._exit_watch_pids = list(pids)
            self._exit_watch = threading.Thread(target=_restore_after_exit,
                                                args=(self.store, pids, self.final_dir, leftovers),
                                                daemon=True, name="WadAlignRestoreAfterGame")
            self._exit_watch.start()

    def leftover_games(self) -> FrozenSet[ProcessId]:
        if not self._games_seen:
            return frozenset()
        running = _game_pids()
        if running is None:
            return frozenset()
        now = {i for i in map(_process_id, running) if i is not None}
        leftovers = frozenset(self._games_seen & now)
        self._games_seen &= now
        if leftovers and leftovers != self._leftovers_told:
            log.warning("[BACKEND] A game from earlier still runs in the background (PID "
                        f"{', '.join(str(pid) for pid, _t in sorted(leftovers))}): it is not this game")
        self._leftovers_told = leftovers
        return leftovers

    def _restore_past_leftovers(self) -> None:
        leftovers = self.leftover_games()
        if not leftovers or _game_pids(leftovers) != []:
            return
        try:
            if self.store.restore(lock_timeout=5.0, final_dir=self.final_dir):
                log.info("[BACKEND] The earlier game's patch is taken out (its process still runs in the background)")
        except WadLocked as e:
            log.warning(f"[BACKEND] The earlier game's patch cannot be taken out yet: {e}")
            _report_leftover_game(e)
        except Exception as e:
            log.warning(f"[BACKEND] The earlier game's patch cannot be taken out yet: {e}")

    def stop(self) -> None:
        self.restore()

    def shutdown(self) -> None:
        self._closing = True
        with self._prepare_wake:
            self._prepare_wake.notify_all()
        with _FILES_LOCK:
            if self.store.applied() and not _game_may_run():
                if _restore(self.store, self.final_dir):
                    log.info("[BACKEND] The game's files are back to their own")

    @staticmethod
    def recover_at_startup() -> None:
        try:
            shutil.rmtree(state_dir() / "cache", ignore_errors=True)
            store = PatchStore(state_dir())
            if not store.applied():
                return
            skins = ", ".join(store.applied_skins()) or "skins"
            pids = _game_pids()
            if pids:
                log.info(f"[BACKEND] {skins} from the last session is still applied and the game runs: "
                         "it is taken out when the game exits")
                threading.Thread(target=_restore_after_exit, args=(store, pids), daemon=True,
                                 name="WadAlignRestoreAfterGame").start()
                return
            log.info(f"[BACKEND] Restoring the game's files left patched by the last session ({skins})")
            if _restore(store):
                log.info("[BACKEND] The game's files are back to their own")
        except Exception as e:
            log.error(f"[BACKEND] Could not restore the game's files at startup: {e}", exc_info=True)
