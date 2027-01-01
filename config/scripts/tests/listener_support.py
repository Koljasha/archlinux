#!/usr/bin/env python3
"""Shared fixtures for the Sway/i3 cascade listener and IPC tests."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import wm_cascade.ipc as cipc
import wm_cascade.listener as cl
import wm_cascade.state as cs

CLEAR_KEYS = ("NIRI_SOCKET", "SWAYSOCK", "I3SOCK", "HYPRLAND_INSTANCE_SIGNATURE")
ENV_KEYS = (
    "XDG_RUNTIME_DIR",
    "PATH",
    "FAKE_WM_STATE",
    "PYTHONDONTWRITEBYTECODE",
    *CLEAR_KEYS,
)
OUTPUT: dict[str, Any] = {
    "name": "eDP-1",
    "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080},
}


def make_window(
    con_id: int,
    sway: bool,
    *,
    focused: bool = False,
    floating: bool = False,
    fullscreen: bool = False,
    app: str = "Alacritty",
    natural_rect: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build a fake i3/sway window node."""
    node: dict[str, Any] = {
        "type": "floating_con" if floating else "con",
        "id": con_id,
        "name": "~",
        "layout": "none" if sway else "splith",
        "floating": "user_on" if floating else "auto_off",
        "focused": focused,
        "fullscreen_mode": 1 if fullscreen else 0,
        "rect": {"x": 0, "y": 0, "width": 800, "height": 600},
        "window_properties": {"class": app, "instance": app, "title": "~"},
    }
    if sway:
        node["app_id"] = app
        if natural_rect is not None:
            node["natural_rect"] = dict(natural_rect)
    else:
        node["window"] = 1000 + con_id
    return node


def make_tree(sway: bool, second_ws: bool = False) -> dict[str, Any]:
    """Build a fake tree with two windows on the focused workspace."""
    container = {
        "type": "con",
        "id": 32,
        "layout": "tabbed",
        "floating": "auto_off",
        "focused": True,
        "nodes": [make_window(30, sway, focused=True), make_window(31, sway)],
    }
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1: term",
        "layout": "splith",
        "output": "eDP-1",
        "focused": True,
        "nodes": [container],
        "floating_nodes": [],
    }
    workspaces = [ws]
    if second_ws:
        workspaces.append(
            {
                "type": "workspace",
                "id": 5,
                "name": "2: web",
                "layout": "splith",
                "output": "eDP-1",
                "focused": False,
                "nodes": [
                    {
                        "type": "con",
                        "id": 52,
                        "layout": "tabbed",
                        "floating": "auto_off",
                        "focused": False,
                        "nodes": [make_window(50, sway), make_window(51, sway)],
                    }
                ],
                "floating_nodes": [],
            }
        )
    output = {
        "type": "output",
        "name": "eDP-1",
        "rect": dict(OUTPUT["rect"]),
        "nodes": workspaces,
    }
    return {"type": "root", "layout": "none", "nodes": [output]}


class FakeIpcServer:
    """Minimal i3-ipc SUBSCRIBE server over a private Unix socket."""

    def __init__(self, path: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        self.path = path
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        self.sock.listen(4)
        self.sock.settimeout(0.05)
        self.conn: socket.socket | None = None
        self.subscribe_payload: bytes | None = None

    def accept(self, timeout: float = 3.0) -> bool:
        """Accept one connection, verify SUBSCRIBE and send the ack frame."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                conn, _ = self.sock.accept()
            except TimeoutError:
                continue
            conn.settimeout(timeout)
            try:
                header = self._read_exact(conn, cipc.HEADER.size)
            except OSError:
                # Probe-only connection (socket_accepts/live_ipc_path).
                conn.close()
                continue
            if self.conn is not None:
                self.conn.close()
            magic, length, msg_type = cipc.HEADER.unpack(header)
            body = self._read_exact(conn, length)
            self.subscribe_payload = body
            self.conn = conn
            conn.sendall(
                cipc.HEADER.pack(magic, len(b'{"success": true}'), cipc.SUBSCRIBE)
                + b'{"success": true}'
            )
            return msg_type == cipc.SUBSCRIBE
        return False

    @staticmethod
    def _read_exact(conn: socket.socket, size: int) -> bytes:
        chunks: list[bytes] = []
        remaining = size
        while remaining > 0:
            chunk = conn.recv(remaining)
            if not chunk:
                raise OSError("unexpected EOF")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def send(self, change: str, container: Mapping[str, Any]) -> None:
        """Send one window event frame."""
        assert self.conn is not None
        body = json.dumps({"change": change, "container": container}).encode("utf-8")
        cipc.send_frame(self.conn, cipc.WINDOW_EVENT, body)

    def send_raw(self, msg_type: int, body: bytes) -> None:
        """Send a raw i3-ipc frame (for malformed event tests)."""
        assert self.conn is not None
        cipc.send_frame(self.conn, msg_type, body)

    def disconnect(self) -> None:
        """Close the current event stream to trigger reconnect."""
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def close(self) -> None:
        self.disconnect()
        self.sock.close()


class FakeClock:
    """Deterministic replacement for time.monotonic in offline tests."""

    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def wait_until(predicate: Any, timeout: float = 3.0) -> bool:
    """Poll predicate until truthy or timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def make_probe_socket(path: str, *, leave_dead: bool = False) -> socket.socket:
    """Bind/listen a Unix socket that accepts probe connections (or close it)."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(path)
    if leave_dead:
        sock.close()
        return sock
    sock.listen(4)
    return sock


HOLDER_CODE = """
import os, signal, sys, time
sys.path.insert(0, sys.argv[1])
import wm_cascade.ipc as cipc
wm = sys.argv[2]
delay = float(sys.argv[3])
auto_exit = float(sys.argv[4])
stopped = [False]
signal.signal(signal.SIGTERM, lambda *_: stopped.__setitem__(0, True))
fd, pid_path = cipc.acquire_singleton(wm)
if fd is None:
    sys.exit(3)
deadline = time.monotonic() + auto_exit if auto_exit > 0 else None
try:
    while not stopped[0]:
        if deadline is not None and time.monotonic() >= deadline:
            break
        time.sleep(0.02)
    if stopped[0] and delay > 0:
        time.sleep(delay)
finally:
    cipc.release_singleton(fd, pid_path)
"""


def spawn_holder(wm: str, env: dict[str, str], *, delay: float = 0.0, auto_exit: float = 0.0):
    """Spawn a fake wm_cascade listener process holding the per-WM flock."""
    return subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-c",
            HOLDER_CODE,
            str(SCRIPTS),
            wm,
            str(delay),
            str(auto_exit),
            "wm_cascade",
            "listen",
            wm,
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


class ListenerFixture(unittest.TestCase):
    """Provide fake IPC sockets, fake swaymsg/i3-msg CLIs and isolated runtime."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="cascade-listener-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.wm_state_file = self.tmp / "wm.json"
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in CLEAR_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        fake = SCRIPTS / "tests" / "fake_wmmsg.py"
        for tool in ("swaymsg", "i3-msg"):
            path = self.bin / tool
            path.write_text(
                f'#!/usr/bin/env bash\nexec python3 -B "{fake}" "{tool}" "$FAKE_WM_STATE" "$@"\n',
                encoding="utf-8",
            )
            path.chmod(0o700)
        os.environ["PATH"] = f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}"
        os.environ["FAKE_WM_STATE"] = str(self.wm_state_file)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        self.env = os.environ.copy()
        self.server: FakeIpcServer | None = None

    def tearDown(self) -> None:
        if self.server is not None:
            self.server.close()
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start_server(self, wm: str) -> FakeIpcServer:
        """Bind the fake IPC socket and export SWAYSOCK/I3SOCK."""
        if self.server is not None:
            self.server.close()
            self.server = None
        path = str(self.runtime / f"{wm}.sock")
        key = "SWAYSOCK" if wm == "sway" else "I3SOCK"
        os.environ[key] = path
        self.env[key] = path
        self.server = FakeIpcServer(path)
        return self.server

    def set_wm_state(
        self, tool: str, *, second_ws: bool = False, sway_commit_reset: bool = False
    ) -> None:
        """Write a fresh fake get_tree/outputs snapshot."""
        self.wm_state_file.write_text(
            json.dumps(
                {
                    "tree": make_tree(tool == "swaymsg", second_ws=second_ws),
                    "outputs": [OUTPUT],
                    "log": [],
                    "next_id": 100,
                    "sway_commit_reset": sway_commit_reset,
                }
            ),
            encoding="utf-8",
        )

    def read_wm_state(self) -> dict[str, Any]:
        return json.loads(self.wm_state_file.read_text(encoding="utf-8"))

    def mutate_wm_state(self, fn: Any) -> None:
        data = self.read_wm_state()
        fn(data)
        self.wm_state_file.write_text(json.dumps(data), encoding="utf-8")

    def add_window(
        self,
        con_id: int,
        sway: bool,
        *,
        app: str = "Alacritty",
        fullscreen: bool = False,
        ws_name: str = "1: term",
        natural_rect: dict[str, int] | None = None,
    ) -> None:
        def change(data: dict[str, Any]) -> None:
            ws = next(
                node for node in data["tree"]["nodes"][0]["nodes"] if node.get("name") == ws_name
            )
            ws["nodes"].append(
                make_window(con_id, sway, app=app, fullscreen=fullscreen, natural_rect=natural_rect)
            )

        self.mutate_wm_state(change)

    def cmds(self) -> list[str]:
        return [
            part.strip()
            for _, joined in self.read_wm_state()["log"]
            for part in joined.split(";")
            if part.strip()
        ]

    def seed(
        self,
        wm: str,
        ws_id: str = "4",
        ids: Any = ("30", "31"),
        *,
        session: str | None = None,
    ) -> dict[str, Any]:
        return cs.commit(wm, ws_id, ids, session=session, layout="tabbed", split="splith")

    def listener(self, wm: str, **kwargs: Any) -> cl.Listener:
        return cl.Listener(wm, **kwargs)

    def state_ids(self, wm: str, ws_id: str = "4") -> list[str]:
        state = cs.load_state(wm, ws_id)
        assert state is not None
        return state["ids"]

    def event_body(self, change: str, con_id: int) -> bytes:
        return json.dumps(
            {"change": change, "container": {"id": con_id, "window": 1000 + con_id}}
        ).encode("utf-8")
