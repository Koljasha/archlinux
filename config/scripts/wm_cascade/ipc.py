"""i3/sway IPC framing, socket discovery, singleton locks and holder classification."""

from __future__ import annotations

import contextlib
import fcntl
import glob
import os
import signal
import socket
import stat
import struct
import subprocess
import time
from collections.abc import Callable, Sequence
from typing import Any

import wm_floating.common as wf

MAGIC = b"i3-ipc"
HEADER = struct.Struct("=6sII")
MAX_PAYLOAD = 64 * 1024 * 1024
SUBSCRIBE = 2
# i3/sway IPC events set bit 31; window = 3 (0x80000002 is the mode event).
WINDOW_EVENT = 0x80000003
POLL_INTERVAL = 0.2
CONNECT_TIMEOUT = 2.0
BACKOFF_INITIAL = 0.5
BACKOFF_MAX = 5.0
SESSION_ENV = {"i3": "I3SOCK", "sway": "SWAYSOCK"}


def take_frames(buffer: bytes) -> tuple[list[tuple[int, bytes]], bytes]:
    """Decode all complete i3-ipc frames; return (frames, incomplete tail)."""
    frames: list[tuple[int, bytes]] = []
    offset = 0
    while len(buffer) - offset >= HEADER.size:
        magic, length, msg_type = HEADER.unpack_from(buffer, offset)
        if magic != MAGIC or length > MAX_PAYLOAD:
            raise wf.ToggleError("invalid i3-ipc header")
        end = offset + HEADER.size + length
        if len(buffer) < end:
            break
        frames.append((msg_type, buffer[offset + HEADER.size : end]))
        offset = end
    return frames, buffer[offset:]


def send_frame(sock: Any, msg_type: int, payload: bytes) -> None:
    """Write one i3-ipc frame to sock."""
    sock.sendall(HEADER.pack(MAGIC, len(payload), msg_type) + payload)


def unix_connector(path: str) -> socket.socket:
    """Open a Unix stream socket to an i3/sway IPC endpoint."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(CONNECT_TIMEOUT)
        sock.connect(path)
    except BaseException:
        sock.close()
        raise
    return sock


def ipc_candidates(wm: str, sock_path: str | None = None) -> list[str]:
    """Return live IPC socket candidates, newest first, for stale-env recovery.

    Listener processes started via autostart before a WM restart can inherit a
    dead I3SOCK/SWAYSOCK; the WM's new socket is discoverable under XDG_RUNTIME_DIR.
    """
    candidates: list[str] = []
    seen: set[str] = set()

    def add(path: str | None) -> None:
        if path and path not in seen and os.path.isabs(path):
            seen.add(path)
            candidates.append(path)

    add(sock_path)
    add(os.environ.get(SESSION_ENV[wm]))
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if runtime and os.path.isabs(runtime):
        patterns = (
            [os.path.join(runtime, "i3", "ipc-socket.*")]
            if wm == "i3"
            else [
                os.path.join(runtime, f"sway-ipc.{os.getuid()}.*.sock"),
                os.path.join(runtime, "sway-ipc.*.sock"),
            ]
        )
        matches: list[tuple[float, str]] = []
        for pattern in patterns:
            for path in glob.glob(pattern):
                try:
                    info = os.stat(path)
                except OSError:
                    continue
                if stat.S_ISSOCK(info.st_mode):
                    matches.append((info.st_mtime, path))
        for _, path in sorted(matches, reverse=True):
            add(path)
    return candidates


def socket_accepts(path: str | None, connector: Callable[[str], Any] = unix_connector) -> bool:
    """True when a Unix socket path actually accepts a connection."""
    if not path:
        return False
    try:
        sock = connector(path)
    except (OSError, ValueError, wf.ToggleError):
        return False
    with contextlib.suppress(OSError, AttributeError):
        sock.close()
    return True


def live_ipc_path(
    wm: str, sock_path: str | None = None, connector: Callable[[str], Any] = unix_connector
) -> str | None:
    """Return the first IPC candidate that actually accepts connections."""
    return next(
        (path for path in ipc_candidates(wm, sock_path) if socket_accepts(path, connector)),
        None,
    )


def _proc_field(pid: int, field: str) -> bytes | None:
    """Read one NUL-separated /proc/<pid> file; None when unreadable."""
    try:
        with open(f"/proc/{pid}/{field}", "rb") as handle:
            return handle.read()
    except OSError:
        return None


ACTIVE_MAX = 1024


def active_socket_path(wm: str, pid: int) -> str:
    """Return the private, PID-scoped record of a listener's connected socket."""
    return os.path.join(wf.lock_dir(), f"cascade-listener-{wm}-{pid}.sock")


def _open_private_regular(path: str) -> int | None:
    """Open a user-owned 0600 regular file safely; reject symlinks/FIFOs/large files."""
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
        or info.st_size > ACTIVE_MAX
    ):
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077
            or info.st_size > ACTIVE_MAX
        ):
            os.close(fd)
            return None
        return fd
    except OSError:
        return None


def _write_active_socket(wm: str, path: str, pid: int | None = None) -> None:
    """Record a connected IPC path atomically in a PID-scoped file."""
    if not path or len(path) > 512 or "\n" in path or "\r" in path:
        return
    target = active_socket_path(wm, pid if pid is not None else os.getpid())
    tmp = f"{target}.{os.urandom(6).hex()}.tmp"
    fd = -1
    try:
        fd = os.open(
            tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            handle.write(path)
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    except OSError:
        pass
    finally:
        if fd >= 0:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def _read_active_socket(wm: str, pid: int) -> str:
    """Read one holder's active socket record, or '' if missing/unsafe/corrupt."""
    fd = _open_private_regular(active_socket_path(wm, pid))
    if fd is None:
        return ""
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            fd = -1
            value = handle.read(ACTIVE_MAX).strip()
        return value if value and len(value) <= 512 and value.isprintable() else ""
    except (OSError, UnicodeError, ValueError):
        return ""
    finally:
        if fd >= 0:
            os.close(fd)


def _remove_active_socket(wm: str, pid: int) -> None:
    """Remove one PID-scoped active record only if it is a private regular file."""
    fd = _open_private_regular(active_socket_path(wm, pid))
    if fd is None:
        return
    os.close(fd)
    with contextlib.suppress(OSError):
        os.unlink(active_socket_path(wm, pid))


def _cleanup_stale_active_records(wm: str) -> None:
    """Remove PID-scoped active records whose PID is no longer alive."""
    prefix, suffix = f"cascade-listener-{wm}-", ".sock"
    try:
        names = os.listdir(wf.lock_dir())
    except OSError:
        return
    for name in names:
        if not name.startswith(prefix) or not name.endswith(suffix):
            continue
        raw = name[len(prefix) : -len(suffix)]
        if not raw.isdigit():
            continue
        pid = int(raw)
        if pid > 0 and pid != os.getpid() and not os.path.exists(f"/proc/{pid}"):
            _remove_active_socket(wm, pid)


def _proc_fds(pid: int) -> list[str] | None:
    """List /proc/<pid>/fd symlink targets; None when unreadable."""
    try:
        entries = list(os.scandir(f"/proc/{pid}/fd"))
        return [os.readlink(entry.path) for entry in entries]
    except OSError:
        return None


def _connected_client_inodes(live_path: str, timeout: float = 2.0) -> set[str] | None:
    """Return client socket:[inode] tokens established to live_path via ``ss -xapn``.

    Only the peer inode of ESTABLISHED lines whose local path is live_path is
    returned; the bound/listening socket inode never counts. None means ss is
    unavailable or its output is unparseable (caller stays conservative).
    """
    try:
        result = subprocess.run(
            ["ss", "-xapn"], capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    lines = result.stdout.splitlines()
    if not any(line.lstrip().startswith(("u_str", "u_seq", "u_dgr")) for line in lines):
        return None
    target = os.path.realpath(live_path)
    clients: set[str] = set()
    for line in lines:
        parts = line.split()
        if len(parts) < 8 or parts[0] != "u_str" or parts[1] != "ESTAB":
            continue
        local_addr, local_ino, peer_ino = parts[4], parts[5], parts[7]
        if (
            local_addr.startswith("/")
            and os.path.realpath(local_addr) == target
            and local_ino.isdigit()
            and peer_ino.isdigit()
            and peer_ino != "0"
        ):
            clients.add(f"socket:[{peer_ino}]")
    return clients


def _holder_uses_live_fd(pid: int, live_path: str) -> bool:
    """True when a readable fd matches a client socket established to live_path.

    Unreadable fds or unavailable/unparseable ss output => conservative healthy.
    """
    fds = _proc_fds(pid)
    clients = _connected_client_inodes(live_path)
    if fds is None or clients is None:
        return True
    return bool(set(fds) & clients)


def _is_listener_cmd(cmd: Sequence[str], wm: str) -> bool:
    """Accept only packaged ``wm_cascade listen <wm>`` or legacy listener invocations."""
    tokens = [str(part) for part in cmd if part]
    if wm not in tokens:
        return False
    if "wm_cascade" in tokens and "listen" in tokens:
        return True
    return any(os.path.basename(token) == "cascade_listener.py" for token in tokens)


def stale_listener_pid(
    wm: str, live_path: str | None, connector: Callable[[str], Any] = unix_connector
) -> int | None:
    """Return the exact PID of our listener holding the lock with a dead socket.

    /proc/<pid>/environ shows the initial env, so a listener that reconnected
    via discovery still looks stale there. Prefer its PID-scoped active socket
    record; also keep healthy any holder whose env/active socket is connectable
    or whose readable fds reference live_path (and any unclassifiable holder).
    """
    lock_path, pid_path = singleton_paths(wm)
    if not os.path.exists(lock_path):
        return None
    try:
        with open(pid_path, encoding="utf-8") as handle:
            pid = int(handle.read().strip())
    except (OSError, UnicodeError, ValueError):
        return None
    if pid <= 0 or pid == os.getpid():
        return None
    cmdline = _proc_field(pid, "cmdline")
    cmd = (cmdline or b"").decode("utf-8", "replace").split("\0")
    if not _is_listener_cmd(cmd, wm):
        return None
    env_raw = _proc_field(pid, "environ")
    if env_raw is None:
        return None  # unreadable environ => unclassifiable, stay conservative
    env = dict(
        entry.split("=", 1)
        for entry in env_raw.decode("utf-8", "replace").split("\0")
        if "=" in entry
    )
    holder_path = env.get(SESSION_ENV[wm], "").strip()
    holder_path = _read_active_socket(wm, pid) or holder_path
    if live_path is not None and holder_path == live_path:
        return None
    if socket_accepts(holder_path, connector):
        return None
    if live_path is not None and _holder_uses_live_fd(pid, live_path):
        return None
    return pid


def singleton_paths(wm: str) -> tuple[str, str]:
    """Return (lock, pid) paths for the per-WM listener singleton."""
    directory = wf.lock_dir()
    return (
        os.path.join(directory, f"cascade-listener-{wm}.lock"),
        os.path.join(directory, f"cascade-listener-{wm}.pid"),
    )


def _write_pid(path: str, pid: int) -> None:
    """Write our PID atomically with mode 0600."""
    tmp = f"{path}.{os.getpid()}.{os.urandom(6).hex()}.tmp"
    fd = -1
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            handle.write(f"{pid}\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError:
        pass
    finally:
        if fd >= 0:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def _remove_pid(path: str) -> bool:
    """Remove the PID file only if it still names our process; report success."""
    try:
        with open(path, encoding="utf-8") as handle:
            if handle.read().strip() != str(os.getpid()):
                return False
        os.unlink(path)
        return True
    except (OSError, UnicodeError):
        return False


def acquire_singleton(wm: str) -> tuple[int | None, str | None]:
    """Take the non-blocking per-WM listener flock; None when already running."""
    lock_path, pid_path = singleton_paths(wm)
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        return None, None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise wf.ToggleError(f"unsafe listener lock: {lock_path}")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.fchmod(fd, 0o600)
    except (OSError, wf.ToggleError):
        os.close(fd)
        return None, None
    _cleanup_stale_active_records(wm)
    _write_pid(pid_path, os.getpid())
    return fd, pid_path


def release_singleton(fd: int | None, pid_path: str | None) -> None:
    """Drop the singleton flock, our PID file and our PID-scoped active record."""
    if fd is None:
        return
    try:
        if pid_path is not None and _remove_pid(pid_path):
            name = os.path.basename(pid_path)
            if name.startswith("cascade-listener-") and name.endswith(".pid"):
                _remove_active_socket(name[len("cascade-listener-") : -len(".pid")], os.getpid())
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _handover_stale(wm: str, timeout: float = 6.0) -> tuple[int | None, str | None]:
    """SIGTERM one stale holder, then retry the flock until it is released."""
    live = live_ipc_path(wm)
    stale = stale_listener_pid(wm, live)
    if stale is not None:
        with contextlib.suppress(OSError):
            os.kill(stale, signal.SIGTERM)
    deadline = time.monotonic() + timeout
    grace = time.monotonic() + 0.3
    while time.monotonic() < deadline:
        # Always retry acquire first: covers a holder exiting during the probe
        # or between a failed acquire and the PID read.
        fd, pid_path = acquire_singleton(wm)
        if fd is not None:
            return fd, pid_path
        if (
            stale is None
            and time.monotonic() > grace
            and stale_listener_pid(wm, live_ipc_path(wm)) is None
        ):
            return None, None  # healthy holder holds the flock; never kill it
        time.sleep(0.05)
    return None, None
