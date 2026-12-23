from __future__ import annotations

import contextlib
import hashlib
import json
import os
import struct
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional

from utils.core.logging import get_logger

from .build import Patch
from .wad import content_digest, head_and_toc_of, read_head_and_toc

log = get_logger()

STATE_VERSION = 2
STATE_JSON = "applied.json"
STATE_BIN = "applied.bin"
STATE_PACK = "originals.pack"
PACK_LIMIT = 512 * 1024 * 1024

LOCK_RETRY_S = 0.25


class PatchError(Exception):
    pass


class WadLocked(PatchError):
    pass


class PatchRecordLost(PatchError):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _same(row: dict, which: str, data: bytes) -> bool:
    if f"{which}_digest" in row:
        return content_digest(data) == row[f"{which}_digest"]
    return _sha256(data) == row.get(f"{which}_sha256")


class OriginalsPack:
    _MAGIC = b"RWO1"
    _HEAD = 4 + 16 + 8

    def __init__(self, path: Path):
        self.path = Path(path)
        self._index: Optional[dict] = None
        self._end = 0
        self._size = 0
        self._checked: set = set()
        self._lock = threading.RLock()

    def size(self) -> int:
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0

    def _scan(self) -> None:
        index: dict = {}
        end = 0
        size = self.size()
        try:
            with open(self.path, "rb") as f:
                while end + self._HEAD <= size:
                    head = f.read(self._HEAD)
                    n = struct.unpack_from("<Q", head, 20)[0] if len(head) == self._HEAD else 0
                    if len(head) != self._HEAD or head[:4] != self._MAGIC or end + self._HEAD + n > size:
                        break
                    index[head[4:20].hex()] = (end + self._HEAD, n)
                    f.seek(n, os.SEEK_CUR)
                    end += self._HEAD + n
        except FileNotFoundError:
            size = 0
        except OSError as e:
            log.debug(f"[WADALIGN] The kept originals cannot be read: {e}")
            index, end = {}, 0
        self._index, self._end, self._size = index, end, size
        self._checked = set()

    def refresh(self) -> None:
        with self._lock:
            if self._index is None or self.size() != self._size:
                self._scan()

    def has(self, digest: str) -> bool:
        with self._lock:
            return digest in self._checked

    def _read(self, digest: str) -> Optional[bytes]:
        where = (self._index or {}).get(digest)
        if where is None:
            return None
        try:
            with open(self.path, "rb") as f:
                f.seek(where[0])
                data = f.read(where[1])
        except OSError:
            return None
        return data if len(data) == where[1] and content_digest(data) == digest else None

    def add(self, items: List[tuple]) -> None:
        with self._lock:
            self.refresh()
            new = {}
            for digest, data in items:
                if digest in self._checked or digest in new:
                    continue
                if content_digest(data) != digest:
                    continue
                if digest in self._index and self._read(digest) is not None:
                    self._checked.add(digest)
                    continue
                new[digest] = data
            if not new:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            added = {}
            at = self._end
            with open(self.path, "r+b" if self.path.exists() else "w+b") as f:
                f.truncate(at)
                f.seek(at)
                for digest, data in new.items():
                    f.write(self._MAGIC + bytes.fromhex(digest) + struct.pack("<Q", len(data)))
                    f.write(data)
                    added[digest] = (at + self._HEAD, len(data))
                    at += self._HEAD + len(data)
                f.flush()
                os.fsync(f.fileno())
            self._index.update(added)
            self._checked.update(added)
            self._end = self._size = at

    def read(self, digest: str) -> Optional[bytes]:
        with self._lock:
            self.refresh()
            data = self._read(digest)
            if data is None:
                self._scan()
                data = self._read(digest)
            if data is not None:
                self._checked.add(digest)
            return data

    def start_over(self) -> None:
        with self._lock:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
            except OSError as e:
                log.debug(f"[WADALIGN] The kept originals could not be cleared: {e}")
                return
            self._index, self._end, self._size, self._checked = {}, 0, 0, set()


def _toc_sha256(head: bytes, toc: bytes) -> str:
    digest = hashlib.sha256(head)
    digest.update(toc)
    return digest.hexdigest()


def _toc_id(path: str) -> str:
    head, toc = read_head_and_toc(path)
    return _toc_sha256(head, toc)


def _write_durably(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _open_rw(path: str, timeout: float, cancelled: Optional[Callable[[], bool]]):
    deadline = time.monotonic() + timeout
    while True:
        try:
            return open(path, "r+b")
        except PermissionError as e:
            if time.monotonic() >= deadline or (cancelled and cancelled()):
                raise WadLocked(f"{os.path.basename(path)} is in use by another program") from e
            time.sleep(LOCK_RETRY_S)


def _keep_times(path: str, times_ns) -> None:
    if not times_ns:
        return
    try:
        os.utime(path, ns=tuple(times_ns))
    except OSError as e:
        log.debug(f"[WADALIGN] Could not keep {os.path.basename(path)}'s times: {e}")


class PatchStore:
    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self._json = self.state_dir / STATE_JSON
        self._bin = self.state_dir / STATE_BIN
        self.pack = OriginalsPack(self.state_dir / STATE_PACK)
        self._lock = threading.RLock()

    def applied(self) -> bool:
        return self._json.exists()

    def applied_skins(self) -> List[str]:
        try:
            return list(json.loads(self._json.read_text(encoding="utf-8")).get("skins", []))
        except (OSError, ValueError):
            return []


    def keep_originals(self, patch: Patch) -> None:
        items = [(s.orig_digest, s.orig) for w in patch.wads for s in w.slots if s.orig is not None]
        with self._lock:
            try:
                if not self.applied() and self.pack.size() > PACK_LIMIT:
                    self.pack.start_over()
                self.pack.add(items)
            except OSError as e:
                log.debug(f"[WADALIGN] Could not keep the game's bytes ahead: {e} (the threshold saves them)")
        for w in patch.wads:
            for s in w.slots:
                s.orig = None


    def apply(self, patch: Patch, *, lock_timeout: float = 5.0,
              cancelled: Optional[Callable[[], bool]] = None) -> None:
        with self._lock:
            self._apply(patch, lock_timeout, cancelled)

    def _apply(self, patch: Patch, lock_timeout: float,
               cancelled: Optional[Callable[[], bool]]) -> None:
        if self.applied():
            raise PatchError("a patch is already applied: restore it first")

        recorded = False
        try:
            with contextlib.ExitStack() as opened:
                files, state_wads, originals = self._checked(patch, opened, lock_timeout, cancelled)
                try:
                    self.state_dir.mkdir(parents=True, exist_ok=True)
                    _write_durably(self._bin, originals)
                    _write_durably(self._json, json.dumps({
                        "version": STATE_VERSION,
                        "bin_digest": content_digest(originals),
                        "skins": patch.skins,
                        "final_dir": patch.final_dir or "",
                        "applied_at": time.time(),
                        "wads": state_wads,
                    }, indent=2).encode("utf-8"))
                except OSError as e:
                    self.discard()
                    raise PatchError(f"cannot save the game's original bytes: {e}") from e
                recorded = True

                for w, sw, f in zip(patch.wads, state_wads, files):
                    if cancelled and cancelled():
                        raise PatchError("cancelled: the game started, or the injection was stopped")
                    for s in w.slots:
                        f.seek(s.off)
                        f.write(s.data)
                    f.close()
                    _keep_times(w.game, sw["times_ns"])
            for w in patch.wads:
                for s in w.slots:
                    s.orig = None
        except BaseException as e:
            if not recorded:
                raise
            log.warning(f"[WADALIGN] Writing the patch failed ({e}): taking it back out")
            try:
                self.restore(lock_timeout=max(lock_timeout, 10.0))
            except Exception as re:
                log.error(f"[WADALIGN] Could not take the patch back out yet: {re}")
            if isinstance(e, PatchError):
                raise
            if isinstance(e, PermissionError):
                raise WadLocked(str(e)) from e
            if isinstance(e, OSError):
                raise PatchError(f"writing the patch failed: {e}") from e
            raise

    def _checked(self, patch: Patch, opened: contextlib.ExitStack, lock_timeout: float,
                 cancelled: Optional[Callable[[], bool]]):
        files, state_wads, originals = [], [], bytearray()
        final_dir = Path(patch.final_dir) if patch.final_dir else None
        self.pack.refresh()
        for w in patch.wads:
            name = os.path.basename(w.game)
            try:
                f = _open_rw(w.game, lock_timeout, cancelled)
                opened.callback(f.close)
                st = os.fstat(f.fileno())
                if st.st_size != w.size or _toc_sha256(*head_and_toc_of(f, name)) != w.toc_sha256:
                    raise PatchError(f"{name} is not the version the patch was built for (did the game update?)")
                rows = []
                for s in w.slots:
                    if len(s.data) != s.csz or content_digest(s.data) != s.new_digest:
                        raise PatchError(f"{name}: the patch's slot at {s.off} is damaged")
                    f.seek(s.off)
                    cur = f.read(s.csz)
                    if content_digest(cur) != s.orig_digest:
                        raise PatchError(f"{name}: the slot at {s.off} no longer holds the game's own bytes")
                    row = {"off": s.off, "csz": s.csz,
                           "orig_digest": s.orig_digest, "new_digest": s.new_digest}
                    if self.pack.has(s.orig_digest):
                        row["packed"] = True
                    else:
                        row["orig_at"] = len(originals)
                        originals += cur
                    rows.append(row)
            except PermissionError as e:
                raise WadLocked(f"{name} is in use by another program") from e
            except (OSError, ValueError, struct.error) as e:
                raise PatchError(f"cannot read {name}: {e}") from e
            row = {"game": w.game, "size": w.size, "toc_sha256": w.toc_sha256,
                   "times_ns": [st.st_atime_ns, st.st_mtime_ns], "slots": rows}
            if final_dir is not None:
                try:
                    row["rel"] = Path(w.game).relative_to(final_dir).as_posix()
                except ValueError:
                    pass
            files.append(f)
            state_wads.append(row)
        return files, state_wads, bytes(originals)


    def _locate(self, w: dict, state: dict, final_dir: Optional[Path]) -> Optional[str]:
        game = w["game"]
        if os.path.isfile(game):
            return game
        if final_dir is not None and w.get("rel") and os.path.normcase(str(final_dir)) != \
                os.path.normcase(state.get("final_dir", "")):
            moved = os.path.join(str(final_dir), *w["rel"].split("/"))
            if os.path.isfile(moved):
                log.info(f"[WADALIGN] {os.path.basename(game)}: the game moved to {final_dir}")
                return moved
        if os.path.isdir(os.path.dirname(game)):
            return game
        return None

    def restore(self, *, lock_timeout: float = 10.0,
                cancelled: Optional[Callable[[], bool]] = None,
                final_dir: Optional[Path] = None) -> bool:
        with self._lock:
            return self._restore(lock_timeout, cancelled, final_dir)

    def _restore(self, lock_timeout: float, cancelled: Optional[Callable[[], bool]],
                 final_dir: Optional[Path]) -> bool:
        if not self.applied():
            return True
        try:
            state = json.loads(self._json.read_text(encoding="utf-8"))
            originals = self._bin.read_bytes()
        except FileNotFoundError as e:
            if not self.applied():
                return True
            self.discard()
            raise PatchRecordLost(f"the saved original bytes are gone ({e})") from e
        except ValueError as e:
            self.discard()
            raise PatchRecordLost(f"the record of the applied patch cannot be read ({e})") from e
        except OSError as e:
            log.warning(f"[WADALIGN] The record of the applied patch cannot be read right now: {e}")
            return False
        if not isinstance(state, dict) or not isinstance(state.get("wads"), list):
            self.discard()
            raise PatchRecordLost("the record of the applied patch is not one this Dalia knows")
        bin_ok = (state["bin_digest"] == content_digest(originals) if "bin_digest" in state
                  else state.get("bin_sha256") == _sha256(originals))
        if not bin_ok:
            self.discard()
            raise PatchRecordLost("the saved original bytes are damaged")
        packed: dict = {}
        for w in state["wads"]:
            for row in w.get("slots", []) if isinstance(w, dict) else []:
                if isinstance(row, dict) and row.get("packed") and row.get("orig_digest") not in packed:
                    kept = self.pack.read(row.get("orig_digest", ""))
                    if kept is None:
                        self.discard()
                        raise PatchRecordLost("the original bytes kept ahead are gone or damaged")
                    packed[row["orig_digest"]] = kept

        def original(row: dict) -> bytes:
            if row.get("packed"):
                return packed[row["orig_digest"]]
            return originals[row["orig_at"]:row["orig_at"] + row["csz"]]

        wads = list(state["wads"])
        for i in range(len(wads) - 1, -1, -1):
            w = wads[i]
            name = os.path.basename(w.get("game", "?"))
            try:
                game = self._locate(w, state, final_dir)
                if game is None:
                    raise PatchError(f"its folder is not there ({os.path.dirname(w['game'])})")
                try:
                    stream = open(game, "rb")
                except FileNotFoundError:
                    log.info(f"[WADALIGN] {name} is gone (game update or repair): nothing to restore")
                    continue
                with stream as f:
                    if (os.fstat(f.fileno()).st_size != w["size"] or
                            _toc_sha256(*head_and_toc_of(f, name)) != w["toc_sha256"]):
                        log.info(f"[WADALIGN] {name} is another version now (game update or repair): nothing to restore")
                        continue
                    changed = False
                    for s in w["slots"]:
                        f.seek(s["off"])
                        if not _same(s, "orig", f.read(s["csz"])):
                            changed = True
                            break
                if not changed:
                    log.debug(f"[WADALIGN] {name} already holds the game's own bytes")
                    _keep_times(game, w.get("times_ns"))
                    continue
                put_back = 0
                with _open_rw(game, lock_timeout, cancelled) as f:
                    for s in w["slots"]:
                        orig = original(s)
                        f.seek(s["off"])
                        if _same(s, "orig", f.read(s["csz"])):
                            continue
                        f.seek(s["off"])
                        f.write(orig)
                        put_back += 1
                    f.flush()
                    os.fsync(f.fileno())
                    for s in w["slots"]:
                        f.seek(s["off"])
                        if not _same(s, "orig", f.read(s["csz"])):
                            raise PatchError(f"{name}: the slot at {s['off']} did not take its original bytes")
                _keep_times(game, w.get("times_ns"))
                log.debug(f"[WADALIGN] Restored {name} ({put_back} slot(s))")
            except (PatchError, OSError, ValueError, KeyError, TypeError, struct.error) as e:
                log.warning(f"[WADALIGN] Could not restore {name} yet: {e}")
                state["wads"] = wads[:i + 1]
                try:
                    _write_durably(self._json, json.dumps(state, indent=2).encode("utf-8"))
                except OSError as we:
                    log.warning(f"[WADALIGN] Could not update the record: {we}")
                return False
        self.discard()
        return True

    def discard(self) -> None:
        for p in (self._json, self._bin):
            try:
                p.unlink()
            except FileNotFoundError:
                pass
