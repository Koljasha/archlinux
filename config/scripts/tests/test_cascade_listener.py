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
    FakeClock,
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
                expected_first = '[con_id="40"] floating enable'
                if wm == "sway":
                    expected_first += ", opacity 0"
                expected_first += (
                    ", resize set 1440 px 810 px, move absolute position 240 px 135 px"
                )
                self.assertEqual(commands, [expected_first, '[con_id="40"] focus'])
                if wm == "sway":
                    self.assertNotIn("opacity 1", " ".join(commands))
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

    def _node_rect(self, con_id: int) -> dict[str, Any]:
        """Return the rect of one node in the fake WM state tree."""

        def find(node: dict[str, Any]) -> dict[str, Any] | None:
            if node.get("id") == con_id:
                return node
            for key in ("nodes", "floating_nodes"):
                for child in node.get(key) or []:
                    hit = find(child)
                    if hit is not None:
                        return hit
            return None

        node = find(self.read_wm_state()["tree"])
        assert node is not None
        return node["rect"]

    def _set_node_rect(self, con_id: int, **fields: int) -> None:
        """Update one node's rect in the fake WM state tree."""

        def patch(node: dict[str, Any]) -> bool:
            if node.get("id") == con_id:
                node["rect"].update(fields)
                return True
            for key in ("nodes", "floating_nodes"):
                for child in node.get(key) or []:
                    if patch(child):
                        return True
            return False

        self.mutate_wm_state(lambda data: patch(data["tree"]))

    def _node_opacity(self, con_id: int) -> float | None:
        """Return the fake node's tracked opacity, or None when unset."""

        def find(node: dict[str, Any]) -> dict[str, Any] | None:
            if node.get("id") == con_id:
                return node
            for key in ("nodes", "floating_nodes"):
                for child in node.get(key) or []:
                    hit = find(child)
                    if hit is not None:
                        return hit
            return None

        node = find(self.read_wm_state()["tree"])
        return None if node is None else node.get("opacity")

    def test_sway_reapplies_size_after_first_commit_reset(self) -> None:
        """Hide with opacity 0, reapply after Sway's first-commit reset, then unhide."""
        self.start_server("sway")
        self.set_wm_state("swaymsg", sway_commit_reset=True)
        self.seed("sway")
        self.add_window(40, sway=True, natural_rect={"width": 1600, "height": 900})
        clock = FakeClock()
        listener = self.listener("sway", clock=clock)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        self.assertEqual(
            self.cmds(),
            [
                (
                    '[con_id="40"] floating enable, opacity 0, resize set 1440 px 810 px, '
                    "move absolute position 240 px 135 px"
                ),
                '[con_id="40"] focus',
            ],
        )
        self.assertEqual(self._node_opacity(40), 0.0)
        self.assertAlmostEqual(listener._pending_timeout(), cl.SWAY_HIDE_POLL, places=5)
        self.assertEqual(self.read_wm_state().get("pending_commits"), [40])
        # First 5 ms check observes the client's first-commit size reset (larger natural size).
        clock.advance(0.005)
        listener.check_pending()
        self.assertEqual(self.cmds()[2], '[con_id="40"] resize set 1440 px 810 px')
        self.assertEqual(self._node_rect(40), {"x": 240, "y": 135, "width": 1440, "height": 810})
        self.assertEqual(self._node_opacity(40), 0.0)
        self.assertEqual(listener._pending["40"].attempts, 1)
        self.assertTrue(listener._pending["40"].reset_seen)
        # Next 5 ms check confirms the post-reset geometry and restores visibility.
        clock.advance(0.005)
        listener.check_pending()
        self.assertEqual(listener._pending, {})
        self.assertEqual(self.cmds()[3], '[con_id="40"] opacity 1')
        self.assertEqual(self._node_opacity(40), 1.0)
        self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)
        self.assertEqual(self.state_ids("sway"), ["30", "31", "40"])

    def test_sway_zero_flash_delayed_commit_and_no_redundant_resize(self) -> None:
        """No opacity 1 and no repeated resize while waiting for a delayed commit."""
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        clock = FakeClock()
        start = clock.now

        def get_tree_commit_reset() -> Any:
            tree = wf.run_json(["swaymsg", "-t", "get_tree"])
            if 0.039 <= clock.now - start < 0.044:

                def patch(node: dict[str, Any]) -> bool:
                    if node.get("id") == 40:
                        node["rect"].update(width=1600, height=900)
                        return True
                    return any(
                        patch(child)
                        for key in ("nodes", "floating_nodes")
                        for child in node.get(key) or []
                    )

                patch(tree)
            return tree

        listener = self.listener("sway", clock=clock, get_tree=get_tree_commit_reset)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        before = len(self.cmds())
        for step in range(1, 8):  # 5..35 ms: geometry still matches, commit has not landed
            clock.advance(0.005)
            listener.check_pending()
            self.assertEqual(self.cmds()[before:], [])
            self.assertIn("40", listener._pending)
            self.assertEqual(self._node_opacity(40), 0.0)
        # At 40 ms the first commit resets size; reapply only then.
        clock.advance(0.005)
        listener.check_pending()
        self.assertEqual(self.cmds()[before:], ['[con_id="40"] resize set 1440 px 810 px'])
        clock.advance(0.005)
        listener.check_pending()
        self.assertEqual(self.cmds()[-1], '[con_id="40"] opacity 1')
        self.assertEqual(self._node_opacity(40), 1.0)
        self.assertEqual(listener._pending, {})

    def test_sway_unhides_after_min_hide_when_reset_not_observed(self) -> None:
        """Small natural size does not set reset_seen; min hide time still caps the wait."""
        self.start_server("sway")
        self.set_wm_state("swaymsg", sway_commit_reset=True)
        self.seed("sway")
        self.add_window(40, sway=True, natural_rect={"width": 400, "height": 300})
        clock = FakeClock()
        listener = self.listener("sway", clock=clock)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        for _ in range(15):  # 75 ms < 80 ms min hide
            clock.advance(0.005)
            listener.check_pending()
            self.assertIn("40", listener._pending)
        self.assertNotIn('[con_id="40"] opacity 1', self.cmds())
        clock.advance(0.005)  # 80 ms
        listener.check_pending()
        self.assertEqual(listener._pending, {})
        self.assertEqual(self.cmds()[-1], '[con_id="40"] opacity 1')

    def test_sway_excluded_and_helper_windows_never_hidden(self) -> None:
        for case in ("excluded", "fullscreen", "helper", "inactive"):
            with self.subTest(case=case):
                self.start_server("sway")
                self.set_wm_state("swaymsg")
                if case != "inactive":
                    self.seed("sway")
                self.add_window(
                    40,
                    sway=True,
                    app="gnome-calculator" if case == "excluded" else "Alacritty",
                    fullscreen=case == "fullscreen",
                )
                if case == "helper":
                    self.mutate_wm_state(
                        lambda data: [
                            node.pop(key, None)
                            for node in data["tree"]["nodes"][0]["nodes"][0]["nodes"]
                            if node.get("id") == 40
                            for key in ("app_id", "window_properties", "window")
                        ]
                    )
                listener = self.listener("sway", clock=FakeClock())
                listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                self.assertEqual(self.cmds(), [])
                self.assertEqual(listener._pending, {})
                self.assertIsNone(self._node_opacity(40))
                self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)

    def test_i3_has_no_deferred_geometry_reapply(self) -> None:
        self.start_server("i3")
        self.set_wm_state("i3-msg", sway_commit_reset=True)
        self.seed("i3")
        self.add_window(40, sway=False)
        clock = FakeClock()
        listener = self.listener("i3", clock=clock, geometry_delay=0.0)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        self._set_node_rect(40, width=800, height=600)
        listener.check_pending()
        self.assertEqual(len(self.cmds()), 2)
        self.assertEqual(listener._pending, {})
        self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)
        self.assertFalse(any("opacity" in cmd for cmd in self.cmds()))

    def test_sway_pending_stops_when_closed_or_inactive(self) -> None:
        for case in ("closed", "inactive"):
            with self.subTest(case=case):
                self.start_server("sway")
                self.set_wm_state("swaymsg", sway_commit_reset=True)
                self.seed("sway")
                self.add_window(40, sway=True)
                clock = FakeClock()
                listener = self.listener("sway", clock=clock)
                listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                before = len(self.cmds())
                self.assertIn("40", listener._pending)
                if case == "closed":
                    self.mutate_wm_state(
                        lambda data: data["tree"]["nodes"][0]["nodes"][0]["floating_nodes"].clear()
                    )
                    listener.handle_event(cipc.WINDOW_EVENT, self.event_body("close", 40))
                    listener.check_pending()
                    self.assertEqual(len(self.cmds()), before)
                else:
                    cs.clear("sway", "4")
                    clock.advance(0.005)
                    listener.check_pending()
                    self.assertEqual(self.cmds()[before:], ['[con_id="40"] opacity 1'])
                self.assertEqual(listener._pending, {})

    def test_sway_hidden_restored_on_guard_failures(self) -> None:
        cases = ("state_removed", "node_removed", "unfloated", "workspace_changed", "tree_error")
        for case in cases:
            with self.subTest(case=case):
                self.start_server("sway")
                self.set_wm_state("swaymsg")
                self.seed("sway")
                self.add_window(40, sway=True)
                clock = FakeClock()
                listener = self.listener("sway", clock=clock)
                listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
                self.assertEqual(self._node_opacity(40), 0.0)
                if case == "state_removed":
                    cs.commit("sway", "4", ["30", "31"])
                elif case == "node_removed":
                    self.mutate_wm_state(
                        lambda data: data["tree"]["nodes"][0]["nodes"][0]["floating_nodes"].clear()
                    )
                elif case == "unfloated":
                    listener.run_command('[con_id="40"] floating disable')
                elif case == "workspace_changed":
                    self.mutate_wm_state(
                        lambda data: data["tree"]["nodes"][0]["nodes"][0].update(
                            {"id": 5, "name": "2: web"}
                        )
                    )
                else:
                    listener.get_tree = lambda: (_ for _ in ()).throw(wf.ToggleError("boom"))
                before = len(self.cmds())
                clock.advance(0.005)
                listener.check_pending()
                self.assertEqual(listener._pending, {})
                self.assertEqual(self.cmds()[before:], ['[con_id="40"] opacity 1'])

    def test_sway_hard_deadline_restores_opacity_when_mismatched(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        clock = FakeClock()
        listener = self.listener("sway", clock=clock, hide_deadline=0.6)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        # Keep the tree permanently mismatched to simulate Sway ignoring resizes.
        for _ in range(20):  # 100 ms, well before the 0.6 s deadline
            clock.advance(0.005)
            self._set_node_rect(40, width=800, height=600)
            listener.check_pending()
            self.assertIn("40", listener._pending)
            self.assertEqual(self._node_opacity(40), 0.0)
        self.assertNotIn('[con_id="40"] opacity 1', self.cmds())
        clock.advance(0.5)  # past hard deadline
        listener.check_pending()
        self.assertEqual(self.cmds()[-1], '[con_id="40"] opacity 1')
        self.assertEqual(listener._pending, {})
        self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)

    def test_sway_pending_timeout_never_exceeds_poll_interval(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        clock = FakeClock()
        listener = self.listener("sway", clock=clock)
        self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        self.assertAlmostEqual(listener._pending_timeout(), cl.SWAY_HIDE_POLL, places=5)
        clock.advance(10.0)  # far past deadline -> clamped, must not busy-spin
        self.assertEqual(listener._pending_timeout(), 0.0)
        listener.check_pending()
        self.assertEqual(listener._pending, {})
        self.assertEqual(listener._pending_timeout(), cipc.POLL_INTERVAL)

    def test_sway_geometry_retries_are_bounded(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        clock = FakeClock()
        listener = self.listener("sway", clock=clock, geometry_retries=2)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        before = len(self.cmds())
        for _ in range(5):
            self._set_node_rect(40, width=800, height=600)
            clock.advance(0.005)
            listener.check_pending()
        reapplies = [cmd for cmd in self.cmds()[before:] if "resize set" in cmd]
        self.assertEqual(reapplies, ['[con_id="40"] resize set 1440 px 810 px'] * 2)
        self.assertEqual(self.cmds()[-1], '[con_id="40"] opacity 1')
        self.assertEqual(listener._pending, {})

    def test_sway_hidden_restored_on_serve_exit_and_reconnect(self) -> None:
        for case in ("stop", "reconnect"):
            with self.subTest(case=case):
                self.start_server("sway")
                self.set_wm_state("swaymsg")
                self.seed("sway")
                self.add_window(40, sway=True)
                errors: list[str] = []
                stop = threading.Event()

                def stuck_tree() -> Any:
                    tree = wf.run_json(["swaymsg", "-t", "get_tree"])
                    for node in cl._walk_windows(tree, True):
                        if wfi3.i3_window_id(node) == 40:
                            node["rect"].update(width=800, height=600)
                    return tree

                listener = self.listener(
                    "sway",
                    should_stop=stop.is_set,
                    sleep=lambda _: None,
                    backoff=0.01,
                    hide_deadline=5.0,
                    get_tree=stuck_tree,
                    log=errors.append,
                )
                thread = threading.Thread(target=listener.serve, daemon=True)
                thread.start()
                try:
                    server = self.server
                    assert server is not None
                    self.assertTrue(server.accept())
                    server.send("new", {"id": 40})
                    self.assertTrue(wait_until(lambda: "40" in self.state_ids("sway")))
                    self.assertTrue(
                        wait_until(lambda: '[con_id="40"] resize set 1440 px 810 px' in self.cmds())
                    )
                    self.assertEqual(self._node_opacity(40), 0.0)
                    if case == "reconnect":
                        server.disconnect()
                        self.assertTrue(wait_until(lambda srv=server: srv.accept(timeout=1)))
                        self.assertTrue(
                            wait_until(lambda: '[con_id="40"] opacity 1' in self.cmds())
                        )
                    else:
                        stop.set()
                        thread.join(timeout=3)
                finally:
                    stop.set()
                    thread.join(timeout=3)
                self.assertFalse(thread.is_alive())
                self.assertEqual(errors, [])
                self.assertEqual(listener._pending, {})
                self.assertIn('[con_id="40"] opacity 1', self.cmds())

    def test_sway_opacity_restore_failure_does_not_crash(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)
        errors: list[str] = []
        real_command = wf.run_i3_command

        def flaky(command: str, tool: str = "swaymsg") -> None:
            if "opacity 1" in command:
                raise wf.ToggleError("fake restore failure")
            real_command(command, tool=tool)

        listener = self.listener("sway", clock=FakeClock(), run_command=flaky, log=errors.append)
        listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        listener._restore_hidden_pending()
        self.assertEqual(listener._pending, {})
        self.assertTrue(errors and "fake restore failure" in errors[0])

    def test_sway_command_failure_unhides_new_window(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway")
        self.add_window(40, sway=True)

        def fail_focus(command: str) -> None:
            if "focus" in command:
                raise wf.ToggleError("fake focus failure")
            wf.run_i3_command(command, tool="swaymsg")

        listener = self.listener("sway", run_command=fail_focus, clock=FakeClock())
        with self.assertRaises(wf.ToggleError):
            listener.handle_event(cipc.WINDOW_EVENT, self.event_body("new", 40))
        self.assertEqual(self.cmds()[-1], '[con_id="40"] opacity 1')
        self.assertEqual(self._node_opacity(40), 1.0)
        self.assertEqual(listener._pending, {})
        self.assertEqual(self.state_ids("sway"), ["30", "31"])

    def test_sway_serve_reapplies_geometry_without_dropping_events(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg", sway_commit_reset=True)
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
            geometry_delay=0.02,
            log=errors.append,
        )
        thread = threading.Thread(target=listener.serve, daemon=True)
        thread.start()
        try:
            server = self.server
            assert server is not None
            self.assertTrue(server.accept())
            server.send("new", {"id": 40})
            server.send("new", {"id": 41})
            self.assertTrue(wait_until(lambda: self.state_ids("sway") == ["30", "31", "40", "41"]))
            self.assertTrue(
                wait_until(
                    lambda: '[con_id="40"] resize set 1440 px 810 px' in self.cmds(), timeout=3
                )
            )
        finally:
            stop.set()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(listener._pending, {})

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
