#!/usr/bin/env python3
"""Offline tests for wm_cascade.listener events, state actions and event loop."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import stat
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from listener_support import (
    ListenerFixture,
    cipc,
    cl,
    cs,
    make_probe_socket,
    wait_until,
)

import wm_floating.common as wf
import wm_floating.i3 as wfi3


class CascadeListenerTest(ListenerFixture):
    """Exercise the listener against fake IPC sockets and fake swaymsg/i3-msg CLIs."""

    def test_new_window_floats_centered_and_appends_id(self) -> None:
        for wm, tool in (("sway", "swaymsg"), ("i3", "i3-msg")):
            with self.subTest(wm=wm):
                server = self.start_server(wm)
                self.set_wm_state(tool)
                before = self.seed(wm)
                self.add_window(40, sway=wm == "sway")
                self.listener(wm).handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                after = cs.load_state(wm, "4")
                assert after is not None
                self.assertEqual(after["ids"], ["30", "31", "40"])
                self.assertEqual((after["layout"], after["split"]), ("tabbed", "splith"))
                self.assertEqual(after["session"], before["session"])
                commands = self.cmds()
                self.assertEqual(
                    commands,
                    [
                        (
                            '[con_id="40"] floating enable, resize set 1440 px 810 px, '
                            "move absolute position 240 px 135 px"
                        ),
                        '[con_id="40"] focus',
                    ],
                )
                self.assertEqual(server.subscribe_payload, None)
                path = Path(cs.state_path(wm, "4"))
                self.assertEqual(stat.S_IMODE(path.lstat().st_mode), 0o600)
                self.assertEqual(
                    next(
                        wfi3.i3_window_id(n)
                        for n in cl._walk_windows(self.read_wm_state()["tree"], wm == "sway")
                        if wfi3.i3_window_id(n) == 40
                    ),
                    40,
                )

    def test_skips_inactive_excluded_fullscreen_and_session_mismatch(self) -> None:
        cases = ("inactive", "excluded", "fullscreen", "session")
        for wm, tool in (("sway", "swaymsg"), ("i3", "i3-msg")):
            for case in cases:
                with self.subTest(wm=wm, case=case):
                    self.start_server(wm)
                    self.set_wm_state(tool)
                    if case != "inactive":
                        before = self.seed(wm, session="other" if case == "session" else None)
                    self.add_window(
                        40,
                        sway=wm == "sway",
                        app="gnome-calculator" if case == "excluded" else "Alacritty",
                        fullscreen=case == "fullscreen",
                    )
                    self.listener(wm).handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                    self.assertEqual(self.cmds(), [])
                    if case != "inactive":
                        self.assertEqual(self.state_ids(wm), before["ids"])

    def test_non_focused_workspace_floats_without_focus(self) -> None:
        for wm, tool in (("sway", "swaymsg"), ("i3", "i3-msg")):
            with self.subTest(wm=wm):
                self.start_server(wm)
                self.set_wm_state(tool, second_ws=True)
                self.seed(wm, "4")
                self.seed(wm, "5", ids=("50", "51"))
                self.add_window(40, sway=wm == "sway", ws_name="2: web")
                self.listener(wm).handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                state = cs.load_state(wm, "5")
                assert state is not None
                self.assertEqual(state["ids"], ["50", "51", "40"])
                self.assertEqual(self.state_ids(wm, "4"), ["30", "31"])
                commands = self.cmds()
                self.assertEqual(len(commands), 1)
                self.assertTrue(commands[0].startswith('[con_id="40"] floating enable'))
                self.assertNotIn("focus", commands[0])

    def test_close_prunes_and_clears_state(self) -> None:
        for wm, tool in (("sway", "swaymsg"), ("i3", "i3-msg")):
            with self.subTest(wm=wm):
                self.start_server(wm)
                self.set_wm_state(tool, second_ws=True)
                self.seed(wm, "4", ids=("30", "31", "40"))
                self.seed(wm, "5", ids=("50",))
                self.add_window(40, sway=wm == "sway")
                listener = self.listener(wm)
                expected = ["30", "31", "40"]
                for closed in (40, 31, 30):

                    def drop(node: dict[str, Any], cid: int = closed) -> None:
                        for key in ("nodes", "floating_nodes"):
                            node[key] = [
                                child for child in node.get(key) or [] if child.get("id") != cid
                            ]
                            for child in node[key]:
                                drop(child, cid)

                    self.mutate_wm_state(lambda data: drop(data["tree"]))
                    listener.handle_event(cipc.WINDOW_EVENT, self.event_body("close", closed))
                    expected.remove(str(closed))
                    remaining = cs.load_state(wm, "4")
                    if expected:
                        assert remaining is not None
                        self.assertEqual(remaining["ids"], expected)
                        self.assertEqual(
                            (remaining["layout"], remaining["split"]), ("tabbed", "splith")
                        )
                    else:
                        self.assertIsNone(remaining)
                        self.assertFalse(Path(cs.state_path(wm, "4")).exists())
                self.assertEqual(self.state_ids(wm, "5"), ["50"])

    def test_close_without_tree_still_prunes_closed_id(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway", ids=("30", "31"))
        self.listener(
            "sway", get_tree=lambda: (_ for _ in ()).throw(wf.ToggleError("boom"))
        ).handle_event(cipc.WINDOW_EVENT, self.event_body("close", 31))
        state = cs.load_state("sway", "4")
        assert state is not None
        self.assertEqual(state["ids"], ["30"])

    def test_subscribe_framing_reconnect_and_bad_events(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        self.add_window(41, sway=True)
        errors: list[str] = []
        stop = threading.Event()
        listener = self.listener(
            "sway",
            should_stop=stop.is_set,
            sleep=lambda _: None,
            backoff=0.01,
            log=errors.append,
        )
        thread = threading.Thread(target=listener.serve, daemon=True)
        thread.start()
        try:
            server = self.server
            assert server is not None
            self.assertTrue(server.accept())
            self.assertEqual(server.subscribe_payload, b'["window"]')
            server.send_raw(cipc.WINDOW_EVENT, b"not-json")
            server.send("new", {"id": 40})
            self.assertTrue(wait_until(lambda: "40" in self.state_ids("sway")))
            server.disconnect()
            self.assertTrue(server.accept())
            server.send("new", {"id": 41})
            self.assertTrue(wait_until(lambda: "41" in self.state_ids("sway")))
        finally:
            stop.set()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(self.state_ids("sway"), ["30", "31", "40", "41"])

    def test_handler_failure_keeps_cascade_and_listener_alive(self) -> None:
        self.start_server("i3")
        self.set_wm_state("i3-msg")
        before = self.seed("i3")
        self.add_window(40, sway=False)
        errors: list[str] = []
        stop = threading.Event()
        calls = {"count": 0}

        def flaky_command(_cmd: str) -> None:
            calls["count"] += 1
            if calls["count"] == 1:
                raise wf.ToggleError("fake command failure")

        listener = self.listener(
            "i3",
            should_stop=stop.is_set,
            run_command=flaky_command,
            sleep=lambda _: None,
            log=errors.append,
        )
        thread = threading.Thread(target=listener.serve, daemon=True)
        thread.start()
        try:
            server = self.server
            assert server is not None
            self.assertTrue(server.accept())
            server.send("new", {"id": 40})
            self.assertTrue(wait_until(lambda: calls["count"] >= 1))
            time.sleep(0.05)
            self.assertEqual(self.state_ids("i3"), before["ids"])
            self.assertTrue(errors and "fake command failure" in errors[0])
            server.send("close", {"id": 31})
            self.assertTrue(wait_until(lambda: self.state_ids("i3") == before["ids"][:1]))
        finally:
            stop.set()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())

    def test_real_i3_event_payload_and_tree_shape(self) -> None:
        """Real i3 window::new payload and get_tree node use id (no con_id)."""
        self.start_server("i3")
        self.set_wm_state("i3-msg")
        self.mutate_wm_state(
            lambda data: data["tree"]["nodes"][0]["nodes"][0].update(
                {"id": 94067710413440, "name": "1: ", "output": "eDP-1"}
            )
        )
        before = self.seed("i3", ws_id="94067710413440")
        # Observed live i3 4.25.1 window::new container shape (trimmed for clarity).
        container = {
            "id": 94067710474032,
            "type": "con",
            "orientation": "none",
            "scratchpad_state": "none",
            "percent": 1.0,
            "urgent": False,
            "marks": [],
            "focused": False,
            "output": "eDP-1",
            "layout": "splith",
            "workspace_layout": "default",
            "last_split_layout": "splith",
            "border": "pixel",
            "current_border_width": 0,
            "rect": {"x": 3, "y": 28, "width": 1914, "height": 1049},
            "deco_rect": {"x": 0, "y": 0, "width": 0, "height": 0},
            "window_rect": {"x": 0, "y": 0, "width": 1914, "height": 1049},
            "geometry": {"x": 0, "y": 0, "width": 800, "height": 600},
            "name": "~",
            "window": 69206019,
            "window_type": "normal",
            "window_properties": {
                "class": "Alacritty",
                "instance": "Alacritty",
                "title": "~",
            },
            "focus": [],
            "fullscreen_mode": 0,
            "sticky": False,
            "floating": "auto_off",
            "swallows": [],
        }
        self.mutate_wm_state(
            lambda data: data["tree"]["nodes"][0]["nodes"][0]["nodes"][0]["nodes"].append(
                {**container, "id": 94067710474032}
            )
        )
        # i3 emits 0x80000003 with the container itself as the event payload field.
        body = json.dumps({"change": "new", "container": container}).encode("utf-8")
        self.listener("i3").handle_event(0x80000003, body)
        after = cs.load_state("i3", "94067710413440")
        assert after is not None
        self.assertEqual(after["ids"], [*before["ids"], "94067710474032"])
        self.assertEqual(after["session"], before["session"])
        self.assertEqual(
            self.cmds(),
            [
                (
                    '[con_id="94067710474032"] floating enable, resize set 1440 px 810 px, '
                    "move absolute position 240 px 135 px"
                ),
                '[con_id="94067710474032"] focus',
            ],
        )
        # The mode event (0x80000002) must never intercept a window.
        self.listener("i3").handle_event(0x80000002, body)
        self.assertEqual(len(self.cmds()), 2)

    def test_discovers_live_socket_when_env_is_stale(self) -> None:
        """A detached listener with dead I3SOCK finds the current i3/ipc-socket.*."""
        self.start_server("i3")
        self.set_wm_state("i3-msg")
        # The live socket is under $XDG_RUNTIME_DIR/i3 (as in a current i3 session).
        i3_dir = self.runtime / "i3"
        i3_dir.mkdir(exist_ok=True)
        discovered = i3_dir / "ipc-socket.119116"
        server = self.server
        assert server is not None
        os.symlink(server.path, discovered)
        os.environ["I3SOCK"] = str(discovered)
        self.env["I3SOCK"] = str(discovered)
        self.seed("i3")
        expected_session = cs.session_fingerprint("i3")
        self.add_window(40, sway=False)
        # Simulate stale env inherited from a previous WM session.
        dead = str(i3_dir / "ipc-socket.999999")
        os.environ["I3SOCK"] = dead
        self.env["I3SOCK"] = dead
        errors: list[str] = []
        stop = threading.Event()
        listener = self.listener(
            "i3", should_stop=stop.is_set, sleep=lambda _: None, log=errors.append
        )
        thread = threading.Thread(target=listener.serve, daemon=True)
        thread.start()
        try:
            server = self.server
            assert server is not None
            self.assertTrue(server.accept(timeout=2))
            server.send("new", {"id": 40})
            self.assertTrue(wait_until(lambda: "40" in self.state_ids("i3"), timeout=2))
        finally:
            stop.set()
            thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(listener.sock_path, str(i3_dir / "ipc-socket.119116"))
        self.assertEqual(os.environ["I3SOCK"], listener.sock_path)
        final_state = cs.load_state("i3", "4")
        assert final_state is not None
        self.assertEqual(final_state["session"], expected_session)

    def test_injected_sock_path_is_honored(self) -> None:
        """An explicit sock_path takes priority over env and runtime discovery."""
        server = self.start_server("i3")
        self.set_wm_state("i3-msg")
        self.seed("i3")
        self.add_window(40, sway=False)
        os.environ["I3SOCK"] = str(self.runtime / "ipc-socket.999999")
        listener = self.listener("i3", sock_path=server.path)
        accepter = threading.Thread(target=server.accept, kwargs={"timeout": 2}, daemon=True)
        accepter.start()
        sock, _ = listener.open_stream()
        accepter.join(timeout=2)
        with contextlib.suppress(OSError):
            sock.close()
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        self.assertEqual(listener.sock_path, server.path)
        self.assertEqual(self.state_ids("i3"), ["30", "31", "40"])
        self.assertEqual(server.subscribe_payload, b'["window"]')
        self.assertEqual(listener.sock_path, server.path)
        self.assertEqual(os.environ["I3SOCK"], server.path)

    def test_sway_stale_env_discovery_and_probe_selection(self) -> None:
        """Sway stale SWAYSOCK + stale socket file: only connectable sockets win."""
        server = self.start_server("sway")
        self.set_wm_state("swaymsg")
        stale_file = str(self.runtime / f"sway-ipc.{os.getuid()}.999999.sock")
        make_probe_socket(stale_file, leave_dead=True)
        live = self.runtime / f"sway-ipc.{os.getuid()}.{os.getpid()}.sock"
        os.symlink(server.path, live)
        os.environ["SWAYSOCK"] = str(live)
        expected_session = cs.session_fingerprint("sway")
        os.environ["SWAYSOCK"] = stale_file
        self.env["SWAYSOCK"] = stale_file
        errors: list[str] = []
        stop = threading.Event()
        listener = self.listener(
            "sway", should_stop=stop.is_set, sleep=lambda _: None, log=errors.append
        )
        thread = threading.Thread(target=listener.serve, daemon=True)
        thread.start()
        try:
            self.assertTrue(server.accept(timeout=2))
            self.assertEqual(cipc.live_ipc_path("sway"), str(live))
            self.assertFalse(cipc.socket_accepts(stale_file))
            self.assertTrue(
                wait_until(
                    lambda: (
                        listener.sock_path == str(live) and listener.session == expected_session
                    ),
                    timeout=1.0,
                )
            )
            self.assertEqual(os.environ["SWAYSOCK"], str(live))
            self.assertEqual(listener.session, expected_session)
        finally:
            stop.set()
            thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_default_sleep_wakes_on_stop(self) -> None:
        """Backoff sleep is stop-aware: SIGTERM during a long backoff wakes promptly."""
        stop = threading.Event()
        listener = self.listener("i3", should_stop=stop.is_set)
        start = time.monotonic()
        result: list[float] = []

        def trigger() -> None:
            time.sleep(0.05)
            stop.set()

        thread = threading.Thread(target=trigger, daemon=True)
        thread.start()
        listener.sleep(5.0)
        result.append(time.monotonic() - start)
        thread.join(timeout=1)
        self.assertLess(result[0], 0.5)

    def test_stop_sleep_never_passes_negative_delay(self) -> None:
        """A clock advancing between the loop check and subtraction must not raise."""
        listener = self.listener("i3")
        delays: list[float] = []
        with (
            unittest.mock.patch.object(cl.time, "monotonic", side_effect=[0.0, 4.9, 10.0]),
            unittest.mock.patch.object(cl.time, "sleep", side_effect=delays.append),
        ):
            listener.sleep(2.0)
        self.assertEqual(delays, [])
        with (
            unittest.mock.patch.object(cl.time, "monotonic", side_effect=[0.0, 0.5, 0.5, 0.5, 2.1]),
            unittest.mock.patch.object(cl.time, "sleep", side_effect=delays.append),
        ):
            listener.sleep(2.0)
        self.assertTrue(delays and all(0 < d <= 0.05 for d in delays))

    def test_cli_signal_stop_releases_singleton(self) -> None:
        server = self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        script = SCRIPTS / "wm-cascade.sh"
        proc = subprocess.Popen(
            [str(script), "listen", "sway"],
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            self.assertTrue(server.accept(timeout=5))
            lock_path, pid_path = cipc.singleton_paths("sway")
            self.assertTrue(wait_until(lambda: Path(pid_path).exists()))
            self.assertEqual(int(Path(pid_path).read_text(encoding="utf-8")), proc.pid)
            self.assertTrue(os.path.exists(lock_path))
            proc.send_signal(signal.SIGTERM)
            stdout, stderr = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, stderr)
            self.assertEqual(stdout, "")
            self.assertFalse(Path(pid_path).exists())
            fd, _ = cipc.acquire_singleton("sway")
            self.assertIsNotNone(fd)
            cipc.release_singleton(fd, pid_path)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)


if __name__ == "__main__":
    unittest.main()
