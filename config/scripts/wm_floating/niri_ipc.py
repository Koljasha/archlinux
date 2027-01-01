"""Niri socket discovery, direct IPC client and action builders."""

from __future__ import annotations

import contextlib
import json
import os
import socket
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Self

from .common import NIRI_IPC_TIMEOUT, ToggleError, run, run_json


def _connect_unix(path: str | Path, timeout: float = 0.5) -> bool:
    """Probe a Unix socket without sending any data."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(str(path))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def niri_socket_candidates() -> list[str]:
    """Return live Niri IPC socket candidates (same order as layout_runtime.NiriIPC)."""
    candidates: list[str] = []
    seen: set[str] = set()

    def add(path: str | None) -> None:
        if path and path not in seen:
            seen.add(path)
            candidates.append(path)

    add(os.environ.get("NIRI_SOCKET"))
    # Only NIRI_SOCKET and XDG_RUNTIME_DIR: no implicit /run/user probe,
    # so tests with a stub CLI never touch a live compositor socket.
    for directory in (os.environ.get("XDG_RUNTIME_DIR"),):
        if not directory:
            continue
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        matches = [
            os.path.join(directory, name)
            for name in names
            if name.startswith("niri.wayland-") and name.endswith(".sock")
        ]
        for path in sorted(matches, key=_mtime_or_zero, reverse=True):
            add(path)
    return candidates


def niri_socket_path() -> str | None:
    """Return the first connectable Niri IPC socket, else None."""
    return next((path for path in niri_socket_candidates() if _connect_unix(path)), None)


def niri_socket_available() -> bool:
    """Probe the live Niri IPC socket (same candidates as layout_runtime.NiriIPC)."""
    return niri_socket_path() is not None


def _mtime_or_zero(path: str) -> float:
    """mtime of a socket, 0 if inaccessible."""
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


NIRI_CLI_QUERY = {
    "Windows": "windows",
    "Workspaces": "workspaces",
    "FocusedWindow": "focused-window",
    "FocusedOutput": "focused-output",
}


class NiriDirectIPC:
    """Persistent newline-delimited JSON IPC to Niri; one socket per cascade click."""

    def __init__(self, path: str | None = None, timeout: float = NIRI_IPC_TIMEOUT) -> None:
        """Remember the socket path and timeout; connect lazily."""
        self.path = path
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self.buf = b""

    def _ensure(self) -> socket.socket:
        """Connect on first use; raise ToggleError when unavailable."""
        if self.sock is None:
            path = self.path or niri_socket_path()
            if path is None:
                raise ToggleError("niri: IPC socket unavailable")
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(self.timeout)
                sock.connect(path)
            except OSError as exc:
                raise ToggleError(f"niri: IPC connect failed: {exc}") from exc
            self.path = path
            self.sock = sock
            self.buf = b""
        return self.sock

    def _reply(self) -> Any:
        """Read one reply line, mapping Err and malformed replies to ToggleError."""
        sock = self._ensure()
        while b"\n" not in self.buf:
            try:
                chunk = sock.recv(65536)
            except OSError as exc:
                self.close()
                raise ToggleError(f"niri: IPC read failed: {exc}") from exc
            if not chunk:
                self.close()
                raise ToggleError("niri: IPC EOF")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        try:
            reply = json.loads(line)
        except ValueError as exc:
            self.close()
            raise ToggleError(f"niri: bad IPC reply: {line[:80]!r}") from exc
        if not isinstance(reply, dict):
            self.close()
            raise ToggleError("niri: non-object IPC reply")
        if "Err" in reply:
            self.close()
            raise ToggleError(f"niri: {reply['Err']}")
        if "Ok" not in reply:
            self.close()
            raise ToggleError(f"niri: unexpected IPC reply: {str(reply)[:80]}")
        return reply["Ok"]

    def query(self, name: str) -> Any:
        """Request a query (e.g. "Windows") and return its Ok payload."""
        sock = self._ensure()
        try:
            sock.sendall((json.dumps(name) + "\n").encode())
        except OSError as exc:
            self.close()
            raise ToggleError(f"niri: IPC send failed: {exc}") from exc
        ok = self._reply()
        return ok.get(name) if isinstance(ok, dict) else None

    def actions(self, actions: Sequence[Mapping[str, Any]]) -> None:
        """Pipeline a burst of Action requests, checking every reply for Err."""
        if not actions:
            return
        sock = self._ensure()
        payload = b"".join(
            (json.dumps({"Action": action}, separators=(",", ":")) + "\n").encode()
            for action in actions
        )
        try:
            sock.sendall(payload)
        except OSError as exc:
            self.close()
            raise ToggleError(f"niri: IPC send failed: {exc}") from exc
        for _ in actions:
            self._reply()

    def action(self, action: Mapping[str, Any]) -> None:
        """Send one Action request."""
        self.actions([action])

    def close(self) -> None:
        """Close the socket and discard buffered replies."""
        if self.sock is not None:
            with contextlib.suppress(OSError):
                self.sock.close()
            self.sock = None
        self.buf = b""

    def __enter__(self) -> Self:
        """Use as a context manager."""
        return self

    def __exit__(self, *_exc: object) -> None:
        """Close the socket on exit."""
        self.close()


def _which(name: str) -> str | None:
    """Find an executable in PATH without importing shutil."""
    for directory in (os.environ.get("PATH") or "").split(os.pathsep):
        if not directory:
            continue
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def niri_direct_allowed() -> bool:
    """True for the real Niri CLI, or when NIRI_DIRECT_IPC=1 opts a test into direct IPC."""
    cli = _which("niri")
    system_cli = cli is not None and os.path.dirname(os.path.realpath(cli)) in (
        "/usr/bin",
        "/usr/local/bin",
        "/bin",
    )
    if not system_cli and os.environ.get("NIRI_DIRECT_IPC") != "1":
        return False  # stubbed CLI: never touch a live Niri socket by accident
    return niri_socket_path() is not None


class NiriClient:
    """Niri operations over one direct socket, falling back to CLI only when unavailable."""

    def __init__(self) -> None:
        """Open a direct IPC client for real Niri; use CLI when stubbed or no socket."""
        self.ipc = NiriDirectIPC() if niri_direct_allowed() else None

    def json(self, name: str) -> Any:
        """Run a query ("Windows", "Workspaces", "FocusedWindow", "FocusedOutput")."""
        if self.ipc is not None:
            return self.ipc.query(name)
        return run_json(["niri", "msg", "--json", NIRI_CLI_QUERY[name]])

    def actions(self, batch: Sequence[tuple[dict[str, Any], list[str]]]) -> None:
        """Run an ordered action burst (pipelined over IPC, sequential via CLI)."""
        if self.ipc is not None:
            self.ipc.actions([action for action, _ in batch])
        else:
            for _, args in batch:
                run(["niri", "msg", "action", *args])

    def try_actions(self, batch: Sequence[tuple[dict[str, Any], list[str]]]) -> None:
        """Run actions one by one, ignoring individual errors (best-effort widths)."""
        for action, args in batch:
            with contextlib.suppress(ToggleError):
                self.actions([(action, args)])

    def close(self) -> None:
        """Close the direct socket if open."""
        if self.ipc is not None:
            self.ipc.close()

    def __enter__(self) -> Self:
        """Use as a context manager."""
        return self

    def __exit__(self, *_exc: object) -> None:
        """Close on exit."""
        self.close()


def niri_action_float(wid: str) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to float a window by id."""
    return {"MoveWindowToFloating": {"id": int(wid)}}, ["move-window-to-floating", "--id", wid]


def niri_action_tile(wid: str) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to tile a window by id."""
    return {"MoveWindowToTiling": {"id": int(wid)}}, ["move-window-to-tiling", "--id", wid]


def niri_action_width_px(wid: str, px: int) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to set fixed window width in logical pixels."""
    return (
        {"SetWindowWidth": {"id": int(wid), "change": {"SetFixed": px}}},
        ["set-window-width", str(px), "--id", wid],
    )


def niri_action_height_px(wid: str, px: int) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to set fixed window height in logical pixels."""
    return (
        {"SetWindowHeight": {"id": int(wid), "change": {"SetFixed": px}}},
        ["set-window-height", str(px), "--id", wid],
    )


def niri_action_width_pct(wid: str, target: str) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to set proportional width; niri-ipc uses percent (50.0)."""
    return (
        {
            "SetWindowWidth": {
                "id": int(wid),
                "change": {"SetProportion": float(target.rstrip("%"))},
            }
        },
        ["set-window-width", target, "--id", wid],
    )


def niri_action_move_floating(wid: str, x: int, y: int) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to move a floating window to fixed x/y."""
    return (
        {
            "MoveFloatingWindow": {
                "id": int(wid),
                "x": {"SetFixed": float(x)},
                "y": {"SetFixed": float(y)},
            }
        },
        ["move-floating-window", "-x", str(x), "-y", str(y), "--id", wid],
    )


def niri_action_focus(wid: str) -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to focus a window by id."""
    return {"FocusWindow": {"id": int(wid)}}, ["focus-window", "--id", wid]


def niri_action_focus_column_first() -> tuple[dict[str, Any], list[str]]:
    """(IPC Action, CLI args) to focus the first column."""
    return {"FocusColumnFirst": {}}, ["focus-column-first"]
