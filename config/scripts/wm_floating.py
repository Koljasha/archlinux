"""Shared constants and helpers for floating-window CLI scripts."""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import socket
import stat
import time
from collections.abc import Generator, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Self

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


def _safe_state_file(path: str) -> None:
    """Reject symlinks, foreign ownership and group/other-accessible state files."""
    info = os.lstat(path)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        raise ToggleError(f"unsafe state file: {path}")


def float_layout_ws_id(ws: Mapping[str, Any]) -> str:
    """Return a path-safe workspace identifier from an i3/sway workspace node."""
    raw = str(ws.get("id") or ws.get("name") or "")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw).strip("_")
    if not slug:
        raise ToggleError("cannot determine workspace id for layout state")
    return slug


def float_layout_state_path(wm: str, ws_id: str) -> str:
    """Return the private runtime path of the stored tiling layout for wm/ws."""
    if not re.fullmatch(r"[a-z0-9_-]+", wm) or not re.fullmatch(r"[a-zA-Z0-9_-]+", ws_id):
        raise ToggleError(f"invalid layout state name: {wm!r}/{ws_id!r}")
    return os.path.join(lock_dir(), f"{FLOAT_LAYOUT_PREFIX}{wm}-{ws_id}.json")


def float_layout_state_files(wm: str) -> list[str]:
    """List stored layout state files for wm (empty when none exist)."""
    if not re.fullmatch(r"[a-z0-9_-]+", wm):
        raise ToggleError(f"invalid WM name for layout state: {wm!r}")
    prefix = f"{FLOAT_LAYOUT_PREFIX}{wm}-"
    try:
        return sorted(
            os.path.join(lock_dir(), name)
            for name in os.listdir(lock_dir())
            if name.startswith(prefix) and name.endswith(".json")
        )
    except OSError as exc:
        raise ToggleError(f"cannot list layout state: {exc}") from exc


def read_float_layout_state(wm: str, ws_id: str) -> dict[str, Any] | None:
    """Read and validate a stored cascade layout state, or None if missing/invalid."""
    path = float_layout_state_path(wm, ws_id)
    try:
        _safe_state_file(path)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                raise ToggleError(f"unsafe state file: {path}")
            with os.fdopen(fd, "r", encoding="utf-8") as handle:
                fd = -1
                data = json.load(handle)
        finally:
            if fd >= 0:
                os.close(fd)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        return None
    except OSError as exc:
        raise ToggleError(f"read layout state: {exc}") from exc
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
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(item))
            for item in ids
        )
    ):
        return None
    return {
        "wm": wm,
        "ws_id": str(data["ws_id"]),
        "layout": str(layout),
        "split": str(split),
        "ids": list(ids),
        "ts": data.get("ts"),
    }


def float_layout_ids(state: Mapping[str, Any]) -> set[str]:
    """Return stored window ids as strings for criteria/focus comparisons."""
    return {str(item) for item in state.get("ids") or []}


def write_float_layout_state(
    wm: str, ws_id: str, layout: str, split: str, ids: Sequence[Any]
) -> None:
    """Atomically write a 0600 layout state file owned by the current user."""
    if layout not in FLOAT_LAYOUTS or split not in FLOAT_SPLITS:
        raise ToggleError(f"invalid layout state: {layout!r}/{split!r}")
    clean_ids = [str(item) for item in ids if re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(item))]
    if not clean_ids:
        raise ToggleError("empty layout state ids")
    path = float_layout_state_path(wm, ws_id)
    tmp = f"{path}.{os.getpid()}.{os.urandom(6).hex()}.tmp"
    payload = {
        "wm": wm,
        "ws_id": ws_id,
        "layout": layout,
        "split": split,
        "ids": clean_ids,
        "ts": round(time.time(), 3),
    }
    fd = -1
    try:
        fd = os.open(
            tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            json.dump(payload, handle)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError as exc:
        raise ToggleError(f"write layout state: {exc}") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def clear_float_layout_state(wm: str, ws_id: str) -> None:
    """Remove our layout state file if present and safe."""
    path = float_layout_state_path(wm, ws_id)
    try:
        _safe_state_file(path)
        os.unlink(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise ToggleError(f"clear layout state: {exc}") from exc


def detect_wm() -> str:
    """Detect the active WM from WM_NAME / XDG_CURRENT_DESKTOP."""
    for var in ("XDG_CURRENT_DESKTOP", "WM_NAME"):
        raw = (os.environ.get(var) or "").lower()
        for name in ("hyprland", "sway", "niri", "i3"):
            if re.search(rf"(?<![a-z0-9]){name}(?![a-z0-9])", raw):
                return name
    raise ToggleError("cannot detect WM; pass i3|sway|hyprland|niri explicitly")


def is_i3_window(node: Mapping[str, Any], sway: bool = False) -> bool:
    """Check whether an i3/sway tree node represents a managed client."""
    if not sway:
        return node.get("window") is not None
    return node.get("type") in SWAY_WINDOW_TYPES and (
        node.get("window") is not None
        or node.get("app_id") is not None
        or bool(node.get("window_properties"))
    )


def i3_window_id(node: Mapping[str, Any]) -> int | str:
    """Return the con_id used in i3/sway criteria for a tree node."""
    return node.get("con_id") or node["id"]


def i3_identifiers(node: Mapping[str, Any], sway: bool = False) -> tuple[Any, ...]:
    """Collect class/instance/title identifiers for exclusion filtering."""
    props = node.get("window_properties") or {}
    if sway:
        return (
            node.get("app_id"),
            props.get("class"),
            props.get("instance"),
            props.get("title"),
            node.get("name"),
        )
    return (props.get("class"), props.get("instance"), props.get("title"), node.get("name"))


def find_i3_focused(
    tree: Mapping[str, Any], sway: bool = False
) -> tuple[Mapping[str, Any], list[Mapping[str, Any]]] | None:
    """Find the deepest focused window node and its ancestor chain."""
    matches: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if node.get("focused") is True and is_i3_window(node, sway):
            matches.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(tree, [])
    return matches[-1] if matches else None


def i3_workspace_state(
    tree: Mapping[str, Any], sway: bool = False
) -> tuple[Mapping[str, Any] | None, list[Mapping[str, Any]], Mapping[str, Any] | None]:
    """Return (focused workspace, ancestors, focused window node) from an i3/sway tree."""
    hit = find_i3_focused(tree, sway)
    if hit is None:
        return None, [], None
    node, ancestors = hit
    ws = next(
        (
            anc
            for anc in reversed(ancestors)
            if anc.get("type") == "workspace" and not str(anc.get("name", "")).startswith("__")
        ),
        None,
    )
    return ws, ancestors, node


def i3_ws_windows(ws: Mapping[str, Any], sway: bool = False) -> list[Mapping[str, Any]]:
    """Return window nodes of a workspace in tree order (tiled, then floating)."""
    found: list[Mapping[str, Any]] = []

    def walk(node: Mapping[str, Any]) -> None:
        if is_i3_window(node, sway):
            found.append(node)
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child)

    for key in ("nodes", "floating_nodes"):
        for child in ws.get(key) or []:
            walk(child)
    return found


def i3_output_rect(
    ws: Mapping[str, Any], ancestors: Sequence[Mapping[str, Any]], sway: bool = False
) -> Mapping[str, Any]:
    """Find the full output rect for the focused i3/sway workspace."""
    if sway:
        output_name = ws.get("output")
        outputs = run_json(["swaymsg", "-t", "get_outputs"])
        output = next((out for out in outputs if out.get("name") == output_name), None)
        if output is not None:
            return output
    output = next(
        (
            anc
            for anc in reversed(ancestors)
            if anc.get("type") == "output" and (anc.get("rect") or {}).get("width", 0) > 0
        ),
        None,
    )
    if output is None:
        raise ToggleError(f"{'sway' if sway else 'i3'}: cannot determine focused output")
    return output


def i3_layout_state(ancestors: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    """Return (nearest tiling layout, split orientation) from ancestors only.

    In i3, leaf window nodes carry a meaningless `layout: "splith"`, so including
    the leaf would mask the real tabbed/stacked container or workspace layout.
    """
    layout = next(
        (str(anc["layout"]) for anc in reversed(ancestors) if anc.get("layout") in FLOAT_LAYOUTS),
        None,
    )
    split = next(
        (str(anc["layout"]) for anc in reversed(ancestors) if anc.get("layout") in FLOAT_SPLITS),
        None,
    )
    return layout or split or "splith", split or "splith"


def i3_tiled_layout_state(ws: Mapping[str, Any], sway: bool = False) -> tuple[str, str] | None:
    """Detect layout/orientation from the focused (else first) participating tiled window.

    Excluded and fullscreen windows never decide the layout; the split orientation
    is taken from that window's own ancestor chain, never from sibling containers.
    """
    participants: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if (
            is_i3_window(node, sway)
            and node.get("floating") not in FLOAT_ON
            and not node.get("fullscreen_mode")
            and not is_excluded(i3_identifiers(node, sway))
        ):
            participants.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(ws, [])
    if not participants:
        return None
    focused = next(
        ((node, ancestors) for node, ancestors in participants if node.get("focused") is True),
        participants[0],
    )
    return i3_layout_state(focused[1])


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
