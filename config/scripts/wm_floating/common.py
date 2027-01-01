"""Shared constants, process helpers, geometry and locking for WM scripts."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import stat
from collections.abc import Generator, Iterable, Mapping, Sequence
from typing import Any

TIMEOUT = 3
FLOAT_SCALE = 0.75
# niri waybar: top bar height 25 + margin 1, relative to the working area.
TOP_RESERVE = 26
FLOAT_ON = frozenset({"user_on", "auto_on"})
CASCADE_REF_OUTPUT = 1920
CASCADE_STEP = 60
# Stored tiling layout for i3/sway cascade (restored when windows become tiled again).
FLOAT_LAYOUTS = frozenset({"tabbed", "stacked", "splith", "splitv"})
FLOAT_SPLITS = frozenset({"splith", "splitv"})
FLOAT_LAYOUT_PREFIX = "toggle-floating-layout-"
# Cascade marker in the layout-watch runtime dir (matches layout_runtime).
NIRI_WATCH_DIR_NAME = "niri-layout-watch"
NIRI_CASCADE_MARKER = "cascade.marker"
NIRI_CASCADE_MARKER_TTL = 5.0
NIRI_CASCADE_ACK = "cascade.ack"
NIRI_MARKER_REPLAY_TIMEOUT = 0.15
NIRI_IPC_TIMEOUT = 1.5

# Extendable list of identifiers that keep their natural size when floated.
EXCLUDE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^pinentry([-].*)?$", re.IGNORECASE),
    re.compile(r"^(gnome[-]?calculator|org\.gnome\.Calculator)$", re.IGNORECASE),
    re.compile(r"^(gnome[-]?screenshot|org\.gnome\.Screenshot)$", re.IGNORECASE),
    re.compile(r"^flameshot$", re.IGNORECASE),
    re.compile(r"^ueberzugpp_.*$", re.IGNORECASE),
)
# Sway 1.12 get_tree uses "con"/"floating_con"; "view" is accepted defensively.
SWAY_WINDOW_TYPES = frozenset({"con", "floating_con", "view"})
HYPRLAND_ADDRESS = re.compile(r"^0x[0-9a-fA-F]+$")


class ToggleError(Exception):
    """Recoverable backend or IPC failure."""


def run(cmd: Sequence[str]) -> str:
    """Run a command with a short timeout, returning stripped stdout."""
    import subprocess

    try:
        result = subprocess.run(
            list(cmd), capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ToggleError(f"{' '.join(cmd)}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToggleError(f"{' '.join(cmd)}: {detail or 'exit ' + str(result.returncode)}")
    return result.stdout.strip()


def run_json(cmd: Sequence[str]) -> Any:
    """Run a command and parse its JSON output."""
    raw = run(cmd)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToggleError(f"{' '.join(cmd)}: invalid JSON: {exc}") from exc


def run_i3_command(command: str, tool: str = "i3-msg") -> None:
    """Run an i3/sway command and check per-command success in its JSON reply."""
    cmd = [tool, "-t", "command", command] if tool == "swaymsg" else [tool, command]
    reply = run_json(cmd)
    if isinstance(reply, list):
        for entry in reply:
            if isinstance(entry, Mapping) and entry.get("success") is False:
                raise ToggleError(f"{tool}: {entry.get('error', 'command failed')}")
    elif isinstance(reply, Mapping) and reply.get("success") is False:
        raise ToggleError(f"{tool}: {reply.get('error', 'command failed')}")


def is_excluded(identifiers: Iterable[str | None]) -> bool:
    """Match any window identifier against the exclusion regexes."""
    return any(
        pattern.search(value) for value in identifiers if value for pattern in EXCLUDE_PATTERNS
    )


def rect_of(output: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the full output rect (not the workarea)."""
    rect = output.get("rect")
    return rect if isinstance(rect, Mapping) else output


def float_geometry(output: Mapping[str, Any]) -> tuple[int, int, int, int]:
    """Compute (width, height, x, y) for a centered 75% window on the full output."""
    rect = rect_of(output)
    ox = round(float(rect.get("x", 0)))
    oy = round(float(rect.get("y", 0)))
    ow = round(float(rect["width"]))
    oh = round(float(rect["height"]))
    width = round(FLOAT_SCALE * ow)
    height = round(FLOAT_SCALE * oh)
    return width, height, round(ox + (ow - width) / 2), round(oy + (oh - height) / 2)


def cascade_geometry(output: Mapping[str, Any], count: int) -> list[tuple[int, int, int, int]]:
    """Compute count centered (width, height, x, y) frames in a diagonal cascade."""
    width, height, base_x, base_y = float_geometry(output)
    rect = rect_of(output)
    dx = round(float(rect["width"]) * CASCADE_STEP / CASCADE_REF_OUTPUT)
    dy = round(float(rect["height"]) * CASCADE_STEP / CASCADE_REF_OUTPUT)
    x0 = base_x - ((count - 1) * dx) // 2
    y0 = base_y - ((count - 1) * dy) // 2
    return [(width, height, x0 + i * dx, y0 + i * dy) for i in range(count)]


def lock_dir() -> str:
    """Return a private, user-owned directory for per-WM lock files."""
    uid = os.getuid()
    fallback = f"/tmp/toggle-floating-{uid}"
    candidate = os.environ.get("XDG_RUNTIME_DIR")
    if candidate and os.path.isabs(candidate):
        try:
            info = os.lstat(candidate)
        except OSError:
            info = None
        if info is not None and stat.S_ISDIR(info.st_mode) and info.st_uid == uid:
            return candidate
    try:
        os.mkdir(fallback, 0o700)
    except FileExistsError:
        pass
    info = os.lstat(fallback)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or stat.S_IMODE(info.st_mode) & 0o077:
        raise ToggleError(f"unsafe lock directory: {fallback}")
    return fallback


@contextlib.contextmanager
def wm_lock(wm: str) -> Generator[None, None, None]:
    """Hold an exclusive per-WM flock across read-state and all follow-up actions."""
    if not re.fullmatch(r"[a-z0-9_-]+", wm):
        raise ToggleError(f"invalid WM name for lock: {wm!r}")
    path = os.path.join(lock_dir(), f"toggle-floating-{wm}.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise ToggleError(f"unsafe lock file: {path}")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def detect_wm() -> str:
    """Detect the active WM from WM_NAME / XDG_CURRENT_DESKTOP."""
    for var in ("XDG_CURRENT_DESKTOP", "WM_NAME"):
        raw = (os.environ.get(var) or "").lower()
        for name in ("hyprland", "sway", "niri", "i3"):
            if re.search(rf"(?<![a-z0-9]){name}(?![a-z0-9])", raw):
                return name
    raise ToggleError("cannot detect WM; pass i3|sway|hyprland|niri explicitly")
