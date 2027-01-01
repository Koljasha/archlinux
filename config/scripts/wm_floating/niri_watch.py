"""Niri layout-watch directory, cascade marker and workspace mode helpers."""

from __future__ import annotations

import contextlib
import json
import os
import stat
import time
from collections.abc import Generator, Mapping, Sequence
from pathlib import Path
from typing import Any

from .common import (
    NIRI_CASCADE_ACK,
    NIRI_CASCADE_MARKER,
    NIRI_CASCADE_MARKER_TTL,
    NIRI_MARKER_REPLAY_TIMEOUT,
    NIRI_WATCH_DIR_NAME,
)
from .niri_ipc import _connect_unix, niri_socket_available


def niri_watch_base() -> Path:
    """Return the private runtime base used by both watcher and marker helper."""
    candidate = os.environ.get("XDG_RUNTIME_DIR")
    if candidate and os.path.isabs(candidate):
        return Path(candidate)
    # Relative XDG_RUNTIME_DIR is invalid per XDG: fall back to cache consistently.
    return Path(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"))


def niri_watch_dir() -> Path | None:
    """Return the watcher's runtime dir if it exists and is user-owned/private."""
    path = niri_watch_base() / NIRI_WATCH_DIR_NAME
    try:
        info = path.lstat()
    except OSError:
        return None
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        return None
    return path


def niri_watcher_alive() -> bool:
    """True when Niri IPC and a ready layout-watch ctl/watcher are available."""
    directory = niri_watch_dir()
    if directory is None or not niri_socket_available():
        return False
    state = niri_watch_state()
    if not isinstance(state, Mapping) or state.get("ready") is not True:
        return False
    pid = state.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return _connect_unix(directory / "ctl.sock")


def _marker_phase_id(path: Path) -> str | None:
    """Read the id of the cascade marker at path, if it is a valid private JSON file."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    phase = data.get("id") if isinstance(data, Mapping) else None
    return phase if isinstance(phase, str) and phase else None


def niri_marker_ack() -> Mapping[str, Any] | None:
    """Read the watcher's cascade phase ack, if published."""
    directory = niri_watch_dir()
    if directory is None:
        return None
    try:
        data = json.loads((directory / NIRI_CASCADE_ACK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, Mapping) else None


def niri_wait_marker_replay(phase: str | None, timeout: float = NIRI_MARKER_REPLAY_TIMEOUT) -> None:
    """Poll cascade.ack with a short 5 ms interval (bounded ≤0.15 s) after rollback only."""
    if not phase or not niri_watcher_alive():
        return
    ack = niri_marker_ack()
    state = niri_watch_state()
    if ack is None or not isinstance(state, Mapping) or ack.get("pid") != state.get("pid"):
        return  # no capable watcher: no ack, no wait
    if ack.get("active_id") != phase and ack.get("done_id") != phase:
        return  # watcher never observed this phase; nothing was buffered
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ack = niri_marker_ack()
        if ack is None or ack.get("pid") != state.get("pid"):
            return
        if ack.get("done_id") == phase:
            return
        time.sleep(0.005)


def niri_end_marker_phase(phase: str | None, wait: bool = False) -> None:
    """Remove our marker phase (if still ours); optionally poll its replay ack (rollback)."""
    directory = niri_watch_dir()
    if directory is not None and phase is not None:
        path = directory / NIRI_CASCADE_MARKER
        with contextlib.suppress(OSError):
            if _marker_phase_id(path) == phase:
                path.unlink(missing_ok=True)
    if wait:
        niri_wait_marker_replay(phase)


@contextlib.contextmanager
def niri_cascade_marker() -> Generator[str | None, None, None]:
    """Publish a short-lived cascade marker with a unique phase id (both directions)."""
    directory = niri_watch_dir()
    if directory is None:
        yield None
        return
    phase = os.urandom(12).hex()
    path = directory / NIRI_CASCADE_MARKER
    tmp = directory / f"{NIRI_CASCADE_MARKER}.{phase}.tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(
                {
                    "expires": time.time() + NIRI_CASCADE_MARKER_TTL,
                    "pid": os.getpid(),
                    "id": phase,
                },
                handle,
            )
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        yield None
        return
    try:
        yield phase
    finally:
        niri_end_marker_phase(phase, wait=False)


def niri_watch_state() -> Mapping[str, Any] | None:
    """Read the layout-watch state.json published in the watcher runtime dir."""
    directory = niri_watch_dir()
    if directory is None:
        return None
    try:
        with open(directory / "state.json", encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        return None
    return state if isinstance(state, Mapping) else None


def niri_ws_mode_known(state: Mapping[str, Any] | None, ws: int | None) -> str | None:
    """Return the watcher's explicit mode for ws, or None when unavailable."""
    if isinstance(state, Mapping) and ws is not None:
        modes = state.get("modes")
        if isinstance(modes, Mapping):
            mode = modes.get(str(ws))
            if mode in ("niri", "max"):
                return str(mode)
        if str(state.get("active_ws")) == str(ws):
            mode = state.get("active_mode")
            if mode in ("niri", "max"):
                return str(mode)
    return None


def niri_ws_mode(state: Mapping[str, Any] | None, ws: int | None) -> str:
    """Return the watcher's mode for ws, falling back to niri."""
    return niri_ws_mode_known(state, ws) or "niri"


def niri_tiled_width_target(
    windows: Sequence[Mapping[str, Any]],
    win_id: str,
    ws: int | None,
    state: Mapping[str, Any] | None,
) -> str:
    """Target width for a floating window when it becomes tiled on ws."""
    if ws is None:
        return "100%"
    tiled = sum(
        1
        for entry in windows
        if isinstance(entry, Mapping)
        and str(entry.get("id")) != win_id
        and entry.get("workspace_id") == ws
        and entry.get("is_floating") is not True
    )
    return "50%" if niri_ws_mode(state, ws) == "niri" and tiled + 1 >= 2 else "100%"
