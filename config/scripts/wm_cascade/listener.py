"""Always-on i3/sway window-event listener driving active cascade state."""

from __future__ import annotations

import contextlib
import json
import os
import select
import signal
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any, NamedTuple

import wm_cascade.ipc as cipc
import wm_cascade.state as cs
import wm_floating.common as wf
import wm_floating.i3 as wfi3

# Sway emits window::new before the client's first commit, which resets the
# floating size while keeping the moved position. Hide the window with opacity 0
# until the post-reset geometry matches, polling every ~5 ms with a hard deadline.
SWAY_HIDE_POLL = 0.005
SWAY_HIDE_MIN = 0.08
SWAY_HIDE_DEADLINE = 0.6
CLOCK_EPS = 1e-6


class _PendingGeometry(NamedTuple):
    """Scheduled check for one hidden Sway floating window's applied geometry."""

    deadline: float
    attempts: int
    ws_id: str
    con_id: str
    width: int
    height: int
    x: int
    y: int
    hidden: bool = True
    new_at: float = 0.0
    hard_deadline: float = 0.0
    reset_seen: bool = False


def _find_chain(root: Mapping[str, Any], con_id: Any) -> list[Mapping[str, Any]] | None:
    """Return the ancestor chain from root to the node with id con_id."""
    here = [root]
    if str(root.get("id")) == str(con_id):
        return here
    for key in ("nodes", "floating_nodes"):
        for child in root.get(key) or []:
            if not isinstance(child, Mapping):
                continue
            hit = _find_chain(child, con_id)
            if hit is not None:
                return [*here, *hit]
    return None


def _walk_windows(node: Mapping[str, Any], sway: bool) -> Iterator[Mapping[str, Any]]:
    """Yield managed window nodes under node in tree order."""
    if wfi3.is_i3_window(node, sway):
        yield node
    for key in ("nodes", "floating_nodes"):
        for child in node.get(key) or []:
            if isinstance(child, Mapping):
                yield from _walk_windows(child, sway)


class Listener:
    """i3/sway window-event listener driving cascade state changes."""

    def __init__(
        self,
        wm: str,
        *,
        sock_path: str | None = None,
        connector: Callable[[str], Any] | None = None,
        should_stop: Callable[[], bool] | None = None,
        run_command: Callable[[str], None] | None = None,
        get_tree: Callable[[], Any] | None = None,
        get_outputs: Callable[[], Any] | None = None,
        sleep: Callable[[float], None] | None = None,
        backoff: float = cipc.BACKOFF_INITIAL,
        max_backoff: float = cipc.BACKOFF_MAX,
        geometry_delay: float = SWAY_HIDE_POLL,
        geometry_retries: int = 0,
        hide_min: float = SWAY_HIDE_MIN,
        hide_deadline: float = SWAY_HIDE_DEADLINE,
        clock: Callable[[], float] | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        """Configure the listener; all external calls are injectable for offline tests."""
        self.wm = wm
        self.sway = wm == "sway"
        self.tool = "swaymsg" if self.sway else "i3-msg"
        self.sock_path = sock_path
        self.connector = connector or cipc.unix_connector
        self.should_stop = should_stop or (lambda: False)
        self.run_command = run_command or (lambda cmd: wf.run_i3_command(cmd, tool=self.tool))
        self.get_tree = get_tree or (lambda: wf.run_json([self.tool, "-t", "get_tree"]))
        self.get_outputs = get_outputs or (
            (lambda: wf.run_json(["swaymsg", "-t", "get_outputs"])) if self.sway else None
        )

        def stop_sleep(seconds: float) -> None:
            """Sleep in short slices so SIGTERM wakes the backoff promptly."""
            deadline = time.monotonic() + max(0.0, seconds)
            while not self.should_stop():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                time.sleep(min(0.05, remaining))

        self.sleep = sleep or stop_sleep
        self.backoff = backoff
        self.max_backoff = max_backoff
        self.log = log or (lambda msg: print(msg, file=sys.stderr))
        self.session = ""
        self.geometry_delay = geometry_delay
        self.geometry_retries = geometry_retries
        self.hide_min = hide_min
        self.hide_deadline = hide_deadline
        self.clock = clock or time.monotonic
        self._pending: dict[str, _PendingGeometry] = {}

    def _ipc_path(self) -> str:
        """Return the configured or environment-provided IPC socket path."""
        return self.sock_path or os.environ.get(cipc.SESSION_ENV[self.wm], "").strip()

    def _open_one(self, path: str) -> tuple[Any, bytes]:
        """Connect to one socket, send SUBSCRIBE ["window"] and validate the ack."""
        sock = self.connector(path)
        try:
            sock.settimeout(cipc.CONNECT_TIMEOUT)
            cipc.send_frame(sock, cipc.SUBSCRIBE, b'["window"]')
            raw = b""
            deadline = time.monotonic() + cipc.CONNECT_TIMEOUT
            while True:
                frames, _ = cipc.take_frames(raw)
                if frames:
                    break
                if self.should_stop():
                    raise wf.ToggleError(f"{self.wm}: stopping")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise wf.ToggleError(f"{self.wm}: timeout before subscribe ack")
                sock.settimeout(min(remaining, cipc.POLL_INTERVAL))
                try:
                    chunk = sock.recv(65536)
                except TimeoutError:
                    if self.should_stop():
                        raise wf.ToggleError(f"{self.wm}: stopping") from None
                    continue
                except OSError:
                    raise
                if not chunk:
                    raise wf.ToggleError(f"{self.wm}: EOF before subscribe ack")
                raw += chunk
            msg_type, body = frames[0]
            if msg_type != cipc.SUBSCRIBE:
                raise wf.ToggleError(f"{self.wm}: unexpected subscribe reply type {msg_type}")
            ack = json.loads(body.decode("utf-8"))
            if not isinstance(ack, Mapping) or ack.get("success") is not True:
                raise wf.ToggleError(f"{self.wm}: subscribe rejected")
            sock.settimeout(None)
            self.sock_path = path
            # Keep i3-msg/swaymsg, session_fingerprint and holder classification
            # aligned with the live socket (initial /proc/environ stays stale).
            os.environ[cipc.SESSION_ENV[self.wm]] = path
            cipc._write_active_socket(self.wm, path)
            self.session = cs.session_fingerprint(self.wm) or self.session
            return sock, raw[cipc.HEADER.size + len(body) :]
        except BaseException:
            with contextlib.suppress(OSError):
                sock.close()
            raise

    def open_stream(self) -> tuple[Any, bytes]:
        """Connect to a live socket and validate SUBSCRIBE ["window"]."""
        candidates = cipc.ipc_candidates(self.wm, self._ipc_path())
        if not candidates:
            raise wf.ToggleError(f"{self.wm}: no {cipc.SESSION_ENV[self.wm]}")
        last_error: Exception | None = None
        for path in candidates:
            try:
                return self._open_one(path)
            except (OSError, ValueError, wf.ToggleError) as exc:
                last_error = exc
        raise last_error or wf.ToggleError(f"{self.wm}: no live IPC socket")

    def read_events(self, sock: Any, buffer: bytes) -> Iterator[tuple[int, bytes]]:
        """Yield frames until EOF, invalid framing, or stop flag."""
        while not self.should_stop():
            self.check_pending()
            try:
                frames, buffer = cipc.take_frames(buffer)
            except wf.ToggleError:
                return
            yield from frames
            if frames:
                continue
            timeout = self._pending_timeout()
            if hasattr(sock, "fileno"):
                try:
                    ready, _, _ = select.select([sock], [], [], timeout)
                except (OSError, ValueError):
                    return
                if self.should_stop():
                    return
                if not ready:
                    continue
            else:
                sock.settimeout(timeout)
            try:
                chunk = sock.recv(65536)
            except (OSError, TimeoutError):
                if hasattr(sock, "fileno") or self.should_stop():
                    return
                continue
            if not chunk:
                return
            buffer += chunk

    def handle_event(self, msg_type: int, body: bytes) -> None:
        """Dispatch one decoded i3-ipc event frame."""
        if msg_type != cipc.WINDOW_EVENT:
            return
        try:
            event = json.loads(body.decode("utf-8"))
        except (UnicodeError, ValueError):
            return
        if not isinstance(event, Mapping):
            return
        container = event.get("container")
        if not isinstance(container, Mapping):
            return
        con_id = container.get("id")
        if con_id is None:
            return
        change = event.get("change")
        if change == "new":
            self.on_new(con_id)
        elif change == "close":
            self.on_close(con_id)

    def _output_rect(
        self, ws: Mapping[str, Any], ancestors: Sequence[Mapping[str, Any]]
    ) -> Mapping[str, Any]:
        """Return the full output rect of the workspace."""
        if self.sway and self.get_outputs is not None and ws.get("output"):
            outputs = self.get_outputs()
            if isinstance(outputs, list):
                match = next(
                    (
                        out
                        for out in outputs
                        if isinstance(out, Mapping) and out.get("name") == ws["output"]
                    ),
                    None,
                )
                if match is not None:
                    return wf.rect_of(match)
        return wfi3.i3_output_rect(ws, ancestors, self.sway)

    def _restore_opacity(self, con_id: str) -> None:
        """Best-effort unhide for a Sway window; never raise from cleanup."""
        if not self.sway:
            return
        try:
            self.run_command(f'[con_id="{con_id}"] opacity 1')
        except Exception as exc:  # noqa: BLE001 - cleanup must not crash the listener
            self.log(
                f"cascade listener ({self.wm}): opacity restore for {con_id}: "
                f"{type(exc).__name__}: {exc}"
            )

    def _finish_hidden(self, item: _PendingGeometry) -> None:
        """Restore visibility once and drop the pending check."""
        if item.hidden:
            self._restore_opacity(item.con_id)
        self._pending.pop(item.con_id, None)

    def _restore_hidden_pending(self) -> None:
        """Unhide every pending window on stop/reconnect and clear pending state."""
        for item in list(self._pending.values()):
            self._finish_hidden(item)
        self._pending.clear()

    def _schedule_geometry(
        self, con_id: Any, ws_id: str, width: int, height: int, x: int, y: int
    ) -> None:
        """Hide a new Sway window and queue ~5 ms geometry checks; i3 never does."""
        if not self.sway:
            return
        target = str(con_id)
        now = self.clock()
        self._pending[target] = _PendingGeometry(
            deadline=now + max(0.0, self.geometry_delay),
            attempts=0,
            ws_id=ws_id,
            con_id=target,
            width=width,
            height=height,
            x=x,
            y=y,
            hidden=True,
            new_at=now,
            hard_deadline=now + self.hide_deadline,
        )

    def _drop_pending(self, con_id: Any) -> None:
        """Forget any scheduled geometry check for a closed window."""
        self._pending.pop(str(con_id), None)

    def _pending_timeout(self) -> float:
        """Return the select timeout needed for the soonest scheduled check."""
        if not self._pending:
            return cipc.POLL_INTERVAL
        soonest = min(item.deadline for item in self._pending.values())
        return min(cipc.POLL_INTERVAL, max(0.0, soonest - self.clock() - CLOCK_EPS))

    def _reschedule(self, item: _PendingGeometry, now: float, reset_seen: bool) -> None:
        """Poll again in ~5 ms, never past the hard deadline."""
        step = max(self.geometry_delay, SWAY_HIDE_POLL)
        self._pending[item.con_id] = item._replace(
            deadline=min(now + step, item.hard_deadline),
            attempts=item.attempts + 1,
            reset_seen=item.reset_seen or reset_seen,
        )

    def _hidden_context(self, item: _PendingGeometry) -> Mapping[str, Any] | None:
        """Return the window node while it is still an active cascade target."""
        tree = self.get_tree()
        if not isinstance(tree, Mapping):
            return None
        chain = _find_chain(tree, item.con_id)
        if chain is None:
            return None
        node = chain[-1]
        if not wfi3.is_i3_window(node, self.sway) or node.get("floating") not in wf.FLOAT_ON:
            return None
        ws = next(
            (
                anc
                for anc in reversed(chain[:-1])
                if anc.get("type") == "workspace" and not str(anc.get("name", "")).startswith("__")
            ),
            None,
        )
        if ws is None or cs.float_layout_ws_id(ws) != item.ws_id:
            return None
        session = self.session or cs.session_fingerprint(self.wm)
        live = [str(wfi3.i3_window_id(win)) for win in _walk_windows(ws, self.sway)]
        state = cs.load_state(self.wm, item.ws_id)
        if (
            state is None
            or item.con_id not in state["ids"]
            or not cs.is_active(self.wm, item.ws_id, session=session, live=lambda _: live)
        ):
            return None
        return node if isinstance(node.get("rect"), Mapping) else None

    def _verify_geometry(self, item: _PendingGeometry, now: float) -> None:
        """Re-apply target size/position until post-reset geometry matches, then unhide."""
        if now + CLOCK_EPS >= item.hard_deadline:
            self._finish_hidden(item)
            return
        try:
            with wf.wm_lock(self.wm):
                node = self._hidden_context(item)
                if node is None:
                    self._finish_hidden(item)
                    return
                rect = node["rect"]
                got = (
                    round(float(rect.get("x", item.x))),
                    round(float(rect.get("y", item.y))),
                    round(float(rect.get("width", 0))),
                    round(float(rect.get("height", 0))),
                )
                parts: list[str] = []
                if (got[2], got[3]) != (item.width, item.height):
                    parts.append(f"resize set {item.width} px {item.height} px")
                if (got[0], got[1]) != (item.x, item.y):
                    parts.append(f"move absolute position {item.x} px {item.y} px")
                reset_seen = item.reset_seen or got[2] > item.width or got[3] > item.height
                exhausted = self.geometry_retries > 0 and item.attempts + 1 >= self.geometry_retries
                if parts:
                    self.run_command(f'[con_id="{item.con_id}"] ' + ", ".join(parts))
                if (
                    exhausted
                    or (
                        not parts and (reset_seen or now - item.new_at + CLOCK_EPS >= self.hide_min)
                    )
                    or now + CLOCK_EPS >= item.hard_deadline
                ):
                    self._finish_hidden(item)
                    return
                self._reschedule(item, now, reset_seen)
        except (wf.ToggleError, OSError, ValueError, TypeError):
            self._finish_hidden(item)

    def check_pending(self) -> None:
        """Run any due Sway hidden-window checks (called by the event loop)."""
        if not self.sway or not self._pending:
            return
        now = self.clock()
        for target, item in list(self._pending.items()):
            if self.should_stop():
                self._restore_hidden_pending()
                return
            if item.deadline - now > CLOCK_EPS:
                continue
            self._pending.pop(target, None)
            self._verify_geometry(item, now)

    def on_new(self, con_id: Any) -> None:
        """Float/center/focus one new window when its workspace is in active cascade."""
        with wf.wm_lock(self.wm):
            tree = self.get_tree()
            if not isinstance(tree, Mapping):
                return
            chain = _find_chain(tree, con_id)
            if chain is None:
                return
            node = chain[-1]
            if (
                not wfi3.is_i3_window(node, self.sway)
                or node.get("fullscreen_mode")
                or wf.is_excluded(wfi3.i3_identifiers(node, self.sway))
            ):
                return
            ws = next(
                (
                    anc
                    for anc in reversed(chain[:-1])
                    if anc.get("type") == "workspace"
                    and not str(anc.get("name", "")).startswith("__")
                ),
                None,
            )
            if ws is None:
                return
            ws_id = cs.float_layout_ws_id(ws)
            session = self.session or cs.session_fingerprint(self.wm)
            live = [str(wfi3.i3_window_id(win)) for win in _walk_windows(ws, self.sway)]
            state = cs.load_state(self.wm, ws_id)
            if (
                state is None
                or str(con_id) in state["ids"]
                or not cs.is_active(self.wm, ws_id, session=session, live=lambda _: live)
            ):
                return
            output = self._output_rect(ws, chain[:-1])
            width, height, x, y = wf.float_geometry(output)
            hidden = ", opacity 0" if self.sway else ""
            commands = [
                (
                    f'[con_id="{con_id}"] floating enable{hidden}, '
                    f"resize set {width} px {height} px, "
                    f"move absolute position {x} px {y} px"
                )
            ]
            if ws.get("focused") is True:
                commands.append(f'[con_id="{con_id}"] focus')
            try:
                self.run_command("; ".join(commands))
            except BaseException:
                if self.sway:
                    self._restore_opacity(str(con_id))
                raise
            self._schedule_geometry(con_id, ws_id, width, height, x, y)
            try:
                cs.append_id(self.wm, ws_id, con_id, session=session)
            except BaseException:
                pending = self._pending.get(str(con_id))
                if pending is not None:
                    self._finish_hidden(pending)
                raise

    def on_close(self, con_id: Any) -> None:
        """Prune a closed con_id from any cascade state that contains it."""
        self._drop_pending(con_id)
        target = str(con_id)
        with wf.wm_lock(self.wm):
            session = self.session or cs.session_fingerprint(self.wm)
            tree: Any = None
            checked = False
            prefix = f"{cs.FLOAT_LAYOUT_PREFIX}{self.wm}-"
            for path in cs.float_layout_state_files(self.wm):
                name = os.path.basename(path)
                if not name.startswith(prefix) or not name.endswith(".json"):
                    continue
                ws_id = name[len(prefix) : -len(".json")]
                state = cs.load_state(self.wm, ws_id)
                if state is None or target not in state["ids"]:
                    continue
                if not checked:
                    checked = True
                    try:
                        tree = self.get_tree()
                    except (wf.ToggleError, OSError, ValueError):
                        tree = {}
                live = (
                    [str(wfi3.i3_window_id(win)) for win in _walk_windows(tree, self.sway)]
                    if isinstance(tree, Mapping) and tree
                    else [i for i in state["ids"] if i != target]
                )
                cs.prune(self.wm, ws_id, [i for i in live if i != target], session=session)

    def serve(self) -> None:
        """Run the reconnect/backoff event loop until should_stop() is True."""
        backoff = self.backoff
        while not self.should_stop():
            sock: Any = None
            try:
                sock, buffer = self.open_stream()
                backoff = self.backoff
                for msg_type, body in self.read_events(sock, buffer):
                    if self.should_stop():
                        break
                    try:
                        self.handle_event(msg_type, body)
                    except Exception as exc:  # noqa: BLE001 - handler failures must not stop us
                        self.log(f"cascade listener ({self.wm}): {type(exc).__name__}: {exc}")
            except Exception as exc:  # noqa: BLE001 - reconnect after any IPC error
                if not self.should_stop():
                    self.log(f"cascade listener ({self.wm}): {type(exc).__name__}: {exc}")
            finally:
                self._restore_hidden_pending()
                if sock is not None:
                    with contextlib.suppress(OSError):
                        sock.close()
            if self.should_stop():
                break
            self.sleep(backoff)
            backoff = min(backoff * 2, self.max_backoff)


def _signal_stop() -> Callable[[], bool]:
    """Install SIGTERM/SIGINT/SIGHUP handlers and return a stop predicate."""
    import threading

    stopped = threading.Event()

    def handler(_signum: int, _frame: Any) -> None:
        stopped.set()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        with contextlib.suppress(ValueError, OSError):
            signal.signal(sig, handler)
    return stopped.is_set


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``wm-cascade.sh listen [i3|sway]``."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in cipc.SESSION_ENV:
        print("usage: wm-cascade.sh listen [i3|sway]", file=sys.stderr)
        return 2
    wm = args[0]
    fd, pid_path = cipc.acquire_singleton(wm)
    if fd is None:
        fd, pid_path = cipc._handover_stale(wm)
    if fd is None:
        return 0
    try:
        Listener(wm, should_stop=_signal_stop()).serve()
    finally:
        cipc.release_singleton(fd, pid_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
