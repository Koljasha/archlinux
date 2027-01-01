"""Private, durable per-workspace layout and cascade state for all supported WMs.

One 0600 file per WM/workspace in the private runtime dir:
``toggle-floating-layout-<wm>-<ws>.json`` for i3/sway (carrying ``layout`` and
``split``) and ``cascade-state-<wm>-<ws>.json`` for other WMs.
Schema: version 1, wm, ws_id, session, ids, ts (plus layout/split on i3/sway).
Legacy i3/sway files without version/session stay valid; the next write stamps
them. Unsafe or corrupt files are inactive and never deleted.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import stat
import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import wm_floating.common as wf
from wm_floating.niri_ipc import niri_socket_candidates

VERSION = 1
LAYOUT_WMS = frozenset({"i3", "sway"})
SUPPORTED_WMS = frozenset({"niri", "hyprland", "sway", "i3", "qtile"})
FLOAT_LAYOUTS = wf.FLOAT_LAYOUTS
FLOAT_SPLITS = wf.FLOAT_SPLITS
FLOAT_LAYOUT_PREFIX = wf.FLOAT_LAYOUT_PREFIX
CASCADE_PREFIX = "cascade-state-"
_ID_RE = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_SESSION_ENV = {"niri": "NIRI_SOCKET", "sway": "SWAYSOCK", "i3": "I3SOCK"}


def _valid_session(token: Any) -> bool:
    """Check that a session fingerprint is a printable, bounded string."""
    return isinstance(token, str) and 1 <= len(token) <= 512 and all(c.isprintable() for c in token)


def _open_secure(path: str) -> int:
    """Open a private regular file without blocking (FIFO/symlink safe).

    lstat rejects non-regular entries before open; O_NONBLOCK|O_NOFOLLOW covers
    a swap between lstat and open, and fstat remains authoritative for type,
    ownership and mode.
    """
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            raise wf.ToggleError(f"unsafe state file: {path}")
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise wf.ToggleError(f"unsafe state file: {path} ({exc})") from exc
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
        ):
            raise wf.ToggleError(f"unsafe state file: {path}")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _secure_read_json(path: str, label: str) -> Any:
    """Read JSON via one secure open; return None on missing/corrupt/bad UTF-8."""
    try:
        fd = _open_secure(path)
    except FileNotFoundError:
        return None
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            fd = -1
            return json.load(handle)
    except (UnicodeDecodeError, ValueError):
        return None
    finally:
        if fd >= 0:
            os.close(fd)


def _write_json_atomic(path: str, payload: Mapping[str, Any], label: str) -> None:
    """Write 0600 JSON via O_EXCL temp + fsync file/dir + os.replace."""
    try:
        os.close(_open_secure(path))
    except FileNotFoundError:
        pass
    tmp = f"{path}.{os.getpid()}.{os.urandom(6).hex()}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = -1
    try:
        fd = os.open(tmp, flags, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        dfd = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError as exc:
        raise wf.ToggleError(f"write {label}: {exc}") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def _unlink_secure(path: str, label: str) -> None:
    """Remove a state file only if its open fd passes private-file checks."""
    try:
        os.close(_open_secure(path))
        os.unlink(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise wf.ToggleError(f"clear {label}: {exc}") from exc


# --- i3/sway layout-state cluster (moved from wm_floating) ---


def float_layout_ws_id(ws: Mapping[str, Any]) -> str:
    """Return a path-safe workspace identifier from an i3/sway workspace node."""
    raw = str(ws.get("id") or ws.get("name") or "")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw).strip("_")
    if not slug:
        raise wf.ToggleError("cannot determine workspace id for layout state")
    return slug


def float_layout_state_path(wm: str, ws_id: str) -> str:
    """Return the private runtime path of the stored tiling layout for wm/ws."""
    if not re.fullmatch(r"[a-z0-9_-]+", wm) or not re.fullmatch(r"[a-zA-Z0-9_-]+", ws_id):
        raise wf.ToggleError(f"invalid layout state name: {wm!r}/{ws_id!r}")
    return os.path.join(wf.lock_dir(), f"{FLOAT_LAYOUT_PREFIX}{wm}-{ws_id}.json")


def float_layout_state_files(wm: str) -> list[str]:
    """List stored layout state files for wm (empty when none exist)."""
    if not re.fullmatch(r"[a-z0-9_-]+", wm):
        raise wf.ToggleError(f"invalid WM name for layout state: {wm!r}")
    prefix = f"{FLOAT_LAYOUT_PREFIX}{wm}-"
    try:
        return sorted(
            os.path.join(wf.lock_dir(), name)
            for name in os.listdir(wf.lock_dir())
            if name.startswith(prefix) and name.endswith(".json")
        )
    except OSError as exc:
        raise wf.ToggleError(f"cannot list layout state: {exc}") from exc


def read_float_layout_state(wm: str, ws_id: str) -> dict[str, Any] | None:
    """Read and validate a stored cascade layout state, or None if missing/invalid."""
    path = float_layout_state_path(wm, ws_id)
    data = _secure_read_json(path, "layout state")
    if not isinstance(data, Mapping):
        return None
    layout = data.get("layout")
    split = data.get("split")
    ids = data.get("ids")
    if (
        data.get("wm") != wm
        or str(data.get("ws_id")) != str(ws_id)
        or layout not in FLOAT_LAYOUTS
        or split not in FLOAT_SPLITS
        or not isinstance(ids, list)
        or not ids
        or any(
            not isinstance(item, (int, str))
            or isinstance(item, bool)
            or not _ID_RE.fullmatch(str(item))
            for item in ids
        )
    ):
        return None
    version = data.get("version")
    if version is not None and (isinstance(version, bool) or version != VERSION):
        return None
    session = data.get("session")
    if session is not None and not _valid_session(session):
        return None
    result = {
        "wm": wm,
        "ws_id": str(data["ws_id"]),
        "layout": str(layout),
        "split": str(split),
        "ids": list(ids),
        "ts": data.get("ts"),
    }
    if version is not None:
        result["version"] = version
    if session is not None:
        result["session"] = session
    return result


def float_layout_ids(state: Mapping[str, Any]) -> set[str]:
    """Return stored window ids as strings for criteria/focus comparisons."""
    return {str(item) for item in state.get("ids") or []}


def write_float_layout_state(
    wm: str,
    ws_id: str,
    layout: str,
    split: str,
    ids: Sequence[Any],
    *,
    version: int | None = None,
    session: str | None = None,
) -> None:
    """Atomically write a 0600 layout state file owned by the current user."""
    if layout not in FLOAT_LAYOUTS or split not in FLOAT_SPLITS:
        raise wf.ToggleError(f"invalid layout state: {layout!r}/{split!r}")
    if version is not None and (isinstance(version, bool) or version != VERSION):
        raise wf.ToggleError(f"unsupported layout state version: {version!r}")
    if session is not None and not _valid_session(session):
        raise wf.ToggleError(f"invalid layout state session: {session!r}")
    clean_ids = [str(item) for item in ids if _ID_RE.fullmatch(str(item))]
    if not clean_ids:
        raise wf.ToggleError("empty layout state ids")
    path = float_layout_state_path(wm, ws_id)
    previous = _secure_read_json(path, "layout state")
    if session is None and isinstance(previous, Mapping):
        prior_session = previous.get("session")
        if _valid_session(prior_session):
            session = prior_session
    payload = {
        "version": VERSION,
        "wm": wm,
        "ws_id": ws_id,
        "layout": layout,
        "split": split,
        "ids": clean_ids,
        "ts": round(time.time(), 3),
    }
    if session is not None:
        payload["session"] = session
    _write_json_atomic(path, payload, "layout state")


def clear_float_layout_state(wm: str, ws_id: str) -> None:
    """Remove our layout state file if present and safe."""
    _unlink_secure(float_layout_state_path(wm, ws_id), "layout state")


# --- per-WM/WS cascade state API ---


def _check_wm(wm: str) -> None:
    """Reject unsupported WM names before touching any path."""
    if wm not in SUPPORTED_WMS:
        raise ValueError(f"unsupported WM for cascade state: {wm!r}")


def ws_key(ws: Any) -> str:
    """Return a path-safe workspace key (existing i3/sway slug or sanitized id)."""
    if isinstance(ws, Mapping):
        try:
            return float_layout_ws_id(ws)
        except wf.ToggleError as exc:
            raise ValueError(str(exc)) from exc
    key = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(ws or "")).strip("_")
    if not key:
        raise ValueError("cannot determine workspace id for cascade state")
    return key


def state_path(wm: str, ws: Any) -> str:
    """Return the private runtime state path of wm/ws."""
    _check_wm(wm)
    key = ws_key(ws)
    if wm in LAYOUT_WMS:
        return float_layout_state_path(wm, key)
    return os.path.join(wf.lock_dir(), f"{CASCADE_PREFIX}{wm}-{key}.json")


def session_fingerprint(wm: str, token: str | None = None) -> str:
    """Return a token for the running WM instance, or '' when unknown.

    niri/sway/i3 use socket path + st_dev/st_ino; Hyprland uses its instance
    signature; Qtile callers pass a runtime ``token`` (e.g. from qtile IPC).
    """
    _check_wm(wm)
    if token is not None:
        return token if _valid_session(token) else ""
    if wm in _SESSION_ENV:
        candidates = (
            niri_socket_candidates() if wm == "niri" else [os.environ.get(_SESSION_ENV[wm])]
        )
        for path in candidates:
            try:
                info = os.stat(path) if path else None
            except OSError:
                continue
            if info is not None and stat.S_ISSOCK(info.st_mode):
                return f"{path}:{info.st_dev}:{info.st_ino}"
        return ""
    return os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or "" if wm == "hyprland" else ""


def load_state(wm: str, ws: Any) -> dict[str, Any] | None:
    """Return a validated cascade record, or None if missing, corrupt or unsafe."""
    _check_wm(wm)
    key = ws_key(ws)
    try:
        data = (
            read_float_layout_state(wm, key)
            if wm in LAYOUT_WMS
            else _secure_read_json(state_path(wm, key), "cascade state")
        )
    except (wf.ToggleError, OSError):
        return None
    if not isinstance(data, Mapping) or data.get("wm") != wm or str(data.get("ws_id")) != key:
        return None
    version = data.get("version")
    if version is not None and (isinstance(version, bool) or version != VERSION):
        return None
    session = data.get("session")
    if session is not None and not _valid_session(session):
        return None
    ids = data.get("ids")
    if not isinstance(ids, list) or any(
        not isinstance(i, (int, str)) or isinstance(i, bool) or not _ID_RE.fullmatch(str(i))
        for i in ids
    ):
        return None
    record = {"version": VERSION, "wm": wm, "ws_id": key, "session": session or ""}
    record.update(ids=[str(i) for i in ids], ts=data.get("ts"))
    return (
        record | {"layout": data["layout"], "split": data["split"]} if wm in LAYOUT_WMS else record
    )


def _commit_session(wm: str, session: str | None, existing: Mapping[str, Any] | None) -> str:
    """Resolve a session token; require an explicit one when no env fingerprint exists."""
    token = session_fingerprint(wm) if session is None else session
    if token:
        if not _valid_session(token):
            raise ValueError("invalid session token for cascade state")
        return token
    if existing is not None and session is None and not existing["session"]:
        return ""  # legacy unstamped state: stay unstamped on rewrite
    raise ValueError(f"cannot determine session for {wm}; pass an explicit session token")


def commit(
    wm: str,
    ws: Any,
    ids: Iterable[Any],
    *,
    session: str | None = None,
    layout: str | None = None,
    split: str | None = None,
) -> dict[str, Any]:
    """Atomically commit cascade ids, preserving layout/split and session when omitted."""
    _check_wm(wm)
    key = ws_key(ws)
    clean = list(dict.fromkeys(str(i) for i in ids))
    if any(not _ID_RE.fullmatch(i) for i in clean):
        raise ValueError("invalid window id in cascade state")
    existing = load_state(wm, key)
    token = _commit_session(wm, session, existing)
    payload = {"version": VERSION, "wm": wm, "ws_id": key, "session": token}
    payload.update(ids=clean, ts=round(time.time(), 3))
    if wm in LAYOUT_WMS:
        lay = layout or (existing["layout"] if existing else None)
        spl = split or (existing["split"] if existing else None)
        if lay not in FLOAT_LAYOUTS or spl not in FLOAT_SPLITS:
            raise ValueError("i3/sway cascade state requires valid layout and split")
        payload.update(layout=lay, split=spl)
    _write_json_atomic(state_path(wm, key), payload, "cascade state")
    return payload


def clear(wm: str, ws: Any) -> None:
    """Remove our cascade state file only if present and safe."""
    _check_wm(wm)
    _unlink_secure(state_path(wm, ws_key(ws)), "cascade state")


def _session_ok(state: Mapping[str, Any], session: str | None) -> bool:
    """Unstamped legacy state is accepted; stamped state requires an exact match."""
    if not state["session"]:
        return True
    expected = session_fingerprint(state["wm"]) if session is None else session
    return bool(expected) and state["session"] == expected


def _update(
    wm: str, ws: Any, ids: list[str], state: Mapping[str, Any], session: str | None
) -> dict[str, Any]:
    """Commit derived ids while keeping the existing session and layout."""
    return commit(
        wm, ws, ids, session=session, layout=state.get("layout"), split=state.get("split")
    )


def append_id(
    wm: str, ws: Any, win_id: Any, *, session: str | None = None
) -> dict[str, Any] | None:
    """Append one window id to an existing state; None when inactive or session mismatch."""
    state = load_state(wm, ws)
    if state is None or not state["ids"] or not _session_ok(state, session):
        return None
    return _update(wm, ws, [*state["ids"], str(win_id)], state, session)


def is_active(wm: str, ws: Any, *, session: str | None = None, live: Any = None) -> bool:
    """True when state is valid for the current session and has non-empty live ids."""
    state = load_state(wm, ws)
    if state is None or not state["ids"] or not _session_ok(state, session):
        return False
    if live is None:
        return True
    found = live(state["ids"]) if callable(live) else live
    alive = {str(i) for i in found}
    return bool(alive.intersection(state["ids"]))


def prune(
    wm: str, ws: Any, live_ids: Iterable[Any], *, session: str | None = None
) -> dict[str, Any] | None:
    """Keep only ids in live_ids, honoring session; clear state when none survive."""
    state = load_state(wm, ws)
    if state is None or not state["ids"] or not _session_ok(state, session):
        return None
    alive = {str(i) for i in live_ids}
    kept = [i for i in state["ids"] if i in alive]
    if not kept:
        clear(wm, ws)
        return None
    return _update(wm, ws, kept, state, session) if kept != state["ids"] else state


def reconcile(
    wm: str, ws: Any, live: Any = None, *, session: str | None = None
) -> dict[str, Any] | None:
    """Prune vanished ids via a live iterable or callback; clear when none survive."""
    state = load_state(wm, ws)
    if state is None or not state["ids"] or not _session_ok(state, session):
        return None
    if live is None:
        return state
    found = live(state["ids"]) if callable(live) else live
    return prune(wm, ws, [] if found is None else found, session=session)
