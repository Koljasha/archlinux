#!/usr/bin/env python3
"""Offline tests: Niri watcher interception of new windows during active cascade."""

from __future__ import annotations

import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
NIRI = SCRIPTS.parent / "niri"
for path in (str(SCRIPTS), str(NIRI)):
    if path not in sys.path:
        sys.path.insert(0, path)

import layout_model as lm  # ty: ignore[import-not-found]
import layout_proto as proto  # ty: ignore[import-not-found]
import layout_runtime as rt  # ty: ignore[import-not-found]
import layout_watch as lw  # ty: ignore[import-not-found]

import wm_cascade.state as cs
import wm_floating.common as wf
import wm_floating.niri_watch as nwatch

ENV_KEYS = (
    "XDG_RUNTIME_DIR",
    "NIRI_SOCKET",
    "SWAYSOCK",
    "I3SOCK",
    "HYPRLAND_INSTANCE_SIGNATURE",
    "PYTHONDONTWRITEBYTECODE",
)
WS = 3
OTHER_WS = 5
OUTPUT = "eDP-1"
SIZE = (1920, 1080)


def window_raw(
    wid: int,
    *,
    ws: int = WS,
    floating: bool = False,
    focused: bool = False,
    app_id: str = "Alacritty",
    title: str = "~",
    col: int = 0,
    tiled: bool = True,
) -> dict[str, Any]:
    """Build a raw Niri window payload (as received on the event stream)."""
    raw: dict[str, Any] = {
        "id": wid,
        "workspace_id": ws,
        "is_floating": floating,
        "is_focused": focused,
        "app_id": app_id,
        "title": title,
    }
    if not floating and tiled:
        raw["layout"] = {
            "pos_in_scrolling_layout": [col, 0],
            "tile_size": [960, 1074],
        }
    return raw


def workspaces_raw(ids: tuple[int, ...] = (WS, OTHER_WS), active: int = WS) -> dict[str, Any]:
    """Build a WorkspacesChanged payload."""
    return {
        "workspaces": [
            {
                "id": wid,
                "idx": wid,
                "name": f"{wid}: ws",
                "output": OUTPUT,
                "is_focused": wid == active,
                "is_active": wid == active,
                "active_window_id": None,
            }
            for wid in ids
        ]
    }


def opened(raw: dict[str, Any]) -> dict[str, Any]:
    return {"WindowOpenedOrChanged": {"window": raw}}


def changed(windows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"WindowsChanged": {"windows": windows}}


def closed(wid: int) -> dict[str, Any]:
    return {"WindowClosed": {"id": wid}}


def activated(ws: int, focused: bool = True) -> dict[str, Any]:
    return {"WorkspaceActivated": {"id": ws, "focused": focused}}


class FakeIPC(rt.NiriIPC):
    """Real NiriIPC queue / reply / drop logic with socket I/O disabled."""

    def __init__(self, model: lm.LayoutModel) -> None:
        super().__init__("stub", model)
        self.enqueued: list[tuple[int, dict[str, Any], str, int]] = []
        self.lines: list[bytes] = []

    def enqueue(
        self,
        token: int,
        action: Any,
        kind: str,
        ws: int,
        selector: Any,
    ) -> None:
        super().enqueue(token, action, kind, ws, selector)
        self.enqueued.append((token, action, kind, ws))

    def event_lines(self) -> list[bytes]:
        lines, self.lines = self.lines, []
        return lines

    def close(self, selector: Any = None) -> None:
        self.queue.clear()
        self.inflight = None

    def actions(self) -> list[dict[str, Any]]:
        return [action for _, action, kind, _ in self.enqueued if kind == "cascade"]

    def inner(self) -> list[dict[str, Any]]:
        return [action["Action"] for action in self.actions()]

    def cascade_queue(self) -> list[tuple[int, bytes, str, int]]:
        return [item for item in self.queue if item[2] == "cascade"]

    def normal_queue(self) -> list[tuple[int, bytes, str, int]]:
        return [item for item in self.queue if item[2] == "action"]


class CascadeOpenTest(unittest.TestCase):
    """Drive real layout_watch.Watcher + LayoutModel + cascade_state offline."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="niri-cascade-open-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.bind(str(self.runtime / "niri.sock"))
        finally:
            sock.close()
        os.environ["NIRI_SOCKET"] = str(self.runtime / "niri.sock")
        self.store = rt.Store()
        self.watchers: list[lw.Watcher] = []
        self.ipc = FakeIPC(lm.LayoutModel())
        self.watcher = self.make_watcher()

    def tearDown(self) -> None:
        for watcher in self.watchers:
            watcher.cleanup()
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_watcher(self) -> lw.Watcher:
        watcher = lw.Watcher(self.store, gaps_path=self.tmp / "workspaces.kdl")
        self.ipc = FakeIPC(watcher.model)
        watcher.ipc = self.ipc
        self.watchers.append(watcher)
        return watcher

    def boot(
        self,
        floating_ids: tuple[int, ...] = (101, 102),
        ws: int = WS,
        extra: tuple[tuple[int, int], ...] = (),
    ) -> None:
        """Bootstrap a ready model with the existing cascade windows floating."""
        watcher = self.watcher
        raw_windows = [window_raw(wid, ws=ws, floating=True) for wid in floating_ids]
        raw_windows.extend(window_raw(wid, ws=other_ws, floating=True) for other_ws, wid in extra)
        watcher.model.feed([{"WorkspacesChanged": workspaces_raw()}, changed(raw_windows)], 0.0)
        watcher.model.set_outputs({OUTPUT: SIZE}, 0.0)
        self.assertTrue(watcher.model.ready)
        self.assertTrue(watcher.model.bootstrapped)
        watcher.model.outbox.clear()
        self.ipc.enqueued.clear()
        self.ipc.queue.clear()

    def commit(
        self, ids: tuple[int, ...] | list[str], ws: int = WS, session: str | None = None
    ) -> None:
        cs.commit("niri", ws, ids, session=session)

    def state_ids(self, ws: int = WS) -> list[str]:
        state = cs.load_state("niri", ws)
        return state["ids"] if state else []

    def feed(
        self, events: list[Any]
    ) -> tuple[list[dict[str, Any]], list[tuple[int, dict[str, Any], int]]]:
        """Run real _process_events; return cascade actions and model outbox."""
        self.watcher._process_events(events)
        return self.ipc.inner(), list(self.watcher.model.outbox)

    def assert_cascade_actions(self, wid: int, *, active: bool = True, ws: int = WS) -> None:
        width, height, x, y = wf.float_geometry({"width": SIZE[0], "height": SIZE[1]})
        expected: list[dict[str, Any]] = [
            {"MoveWindowToFloating": {"id": wid}},
            {"SetWindowWidth": {"id": wid, "change": {"SetFixed": width}}},
            {"SetWindowHeight": {"id": wid, "change": {"SetFixed": height}}},
            {
                "MoveFloatingWindow": {
                    "id": wid,
                    "x": {"SetFixed": float(x)},
                    "y": {"SetFixed": float(y - wf.TOP_RESERVE)},
                }
            },
        ]
        if active:
            expected.append({"FocusWindow": {"id": wid}})
        actions = [a for a in self.ipc.inner() if str(wid) in json.dumps(a)]
        self.assertEqual(actions, expected)
        self.assertTrue(
            all(
                kind == "cascade" and q_ws == ws and "Action" in action
                for _, action, kind, q_ws in self.ipc.enqueued
            )
        )

    def test_active_state_new_window_floats_and_appends_id(self) -> None:
        self.boot()
        self.commit((101, 102))
        state = cs.load_state("niri", WS)
        assert state is not None
        session = state["session"]

        cascaded, outbox = self.feed([opened(window_raw(500, focused=True))])
        self.assert_cascade_actions(500)
        self.assertEqual(cascaded, self.ipc.inner())
        win = self.watcher.model.windows[500]
        self.assertTrue(win["is_floating"])
        self.assertEqual(win["layout"], {})
        self.assertEqual(self.watcher.model.columns, {})
        self.assertFalse(any("SetWindowWidth" in a["Action"] for _, a, _ in outbox))
        self.assertEqual(self.state_ids(), ["101", "102", "500"])
        after = cs.load_state("niri", WS)
        assert after is not None
        self.assertEqual(after["session"], session)
        path = Path(cs.state_path("niri", WS))
        self.assertEqual(stat.S_IMODE(path.lstat().st_mode), 0o600)
        # One focus action only (no duplicate from the generic focus-new-window rule).
        focus_calls = [a for a in self.ipc.inner() if "FocusWindow" in a]
        self.assertEqual(focus_calls, [{"FocusWindow": {"id": 500}}])

    def test_repeated_events_no_duplicate_actions(self) -> None:
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(len(self.ipc.enqueued), 5)
        self.feed([opened(window_raw(500, floating=False, focused=True))])
        self.feed(
            [
                changed(
                    [
                        window_raw(101, floating=True),
                        window_raw(102, floating=True),
                        window_raw(500),
                    ]
                )
            ]
        )
        self.assertEqual(len(self.ipc.enqueued), 5)
        self.assertTrue(self.watcher.model.windows[500]["is_floating"])
        self.assertEqual(self.state_ids(), ["101", "102", "500"])

    def test_excluded_and_helper_windows_are_tiled_normally(self) -> None:
        self.boot()
        self.commit((101, 102))
        for wid, app in ((501, "pinentry-gtk-2"), (502, "ueberzugpp_preview")):
            with self.subTest(app=app):
                cascaded, outbox = self.feed([opened(window_raw(wid, app_id=app))])
                self.assertEqual(cascaded, [])
                self.assertIn(wid, self.watcher.model.windows)
                self.assertTrue(any("SetWindowWidth" in a["Action"] for _, a, _ in outbox))
                self.assertEqual(self.state_ids(), ["101", "102"])

    def test_fullscreen_flag_best_effort(self) -> None:
        self.boot()
        self.commit((101, 102))
        raw = window_raw(503)
        raw["is_fullscreen"] = True
        cascaded, _ = self.feed([opened(raw)])
        self.assertEqual(cascaded, [])
        self.assertEqual(self.state_ids(), ["101", "102"])

    def test_session_mismatch_ignores_state(self) -> None:
        self.boot()
        self.commit((101, 102), session="stale-session-fingerprint")
        before = cs.load_state("niri", WS)
        cascaded, outbox = self.feed([opened(window_raw(504))])
        self.assertEqual(cascaded, [])
        self.assertTrue(any("SetWindowWidth" in a["Action"] for _, a, _ in outbox))
        self.assertEqual(cs.load_state("niri", WS), before)

    def test_no_state_normal_tiling(self) -> None:
        self.boot(floating_ids=())
        cascaded, outbox = self.feed([opened(window_raw(505))])
        self.assertEqual(cascaded, [])
        self.assertTrue(any("SetWindowWidth" in a["Action"] for _, a, _ in outbox))
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())

    def test_background_workspace_float_without_focus_steal(self) -> None:
        self.boot(extra=((OTHER_WS, 201), (OTHER_WS, 202)))
        self.commit((201, 202), ws=OTHER_WS)
        cascaded, outbox = self.feed([opened(window_raw(600, ws=OTHER_WS))])
        self.assert_cascade_actions(600, active=False, ws=OTHER_WS)
        self.assertEqual(cascaded, self.ipc.inner())
        self.assertFalse(any("FocusWindow" in a for a in cascaded))
        self.assertEqual(outbox, [])
        self.assertEqual(self.state_ids(OTHER_WS), ["201", "202", "600"])
        self.assertEqual(self.state_ids(WS), [])

    def test_marker_buffered_replay_floats_while_state_active(self) -> None:
        self.boot()
        self.commit((101, 102))
        lines = [(json.dumps(opened(window_raw(700, focused=True))) + "\n").encode()]
        with nwatch.niri_cascade_marker():
            self.ipc.lines = list(lines)
            self.watcher._read_events()
            self.assertEqual(self.watcher.event_buffer, lines)
            self.assertEqual(self.ipc.enqueued, [])
            self.assertNotIn(700, self.watcher.model.windows)
        self.watcher._read_events()
        self.assert_cascade_actions(700)
        self.assertEqual(self.state_ids(), ["101", "102", "700"])

    def test_marker_buffered_replay_tiles_when_state_cleared_by_unfloat(self) -> None:
        self.boot()
        self.commit((101, 102))
        # Pre-existing queued cascade actions must be purged on state clear.
        self.ipc.enqueue(
            -499, {"Action": {"FocusWindow": {"id": 499}}}, "cascade", WS, self.watcher.selector
        )
        lines = [(json.dumps(opened(window_raw(701, focused=True))) + "\n").encode()]
        with nwatch.niri_cascade_marker():
            self.ipc.lines = list(lines)
            self.watcher._read_events()
            cs.clear("niri", WS)  # CLI clears state in finally before ending marker
        self.ipc.enqueued.clear()
        self.watcher._read_events()
        self.assertEqual(self.ipc.inner(), [])
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertFalse(self.watcher.model.windows[701]["is_floating"])
        self.assertTrue(
            any("SetWindowWidth" in a["Action"] for _, a, _ in self.watcher.model.outbox)
        )
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())

    def test_close_prunes_and_clears_state(self) -> None:
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500))])
        self.assertEqual(self.state_ids(), ["101", "102", "500"])
        self.feed([closed(500)])
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertNotIn(500, self.watcher.cascade.hold)
        self.feed([closed(101)])
        self.assertEqual(self.state_ids(), ["102"])
        self.feed([closed(102)])
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())
        self.assertEqual(self.watcher.cascade.hold, {})

    def test_workspace_removal_clears_state(self) -> None:
        self.boot()
        self.commit((101, 102))
        self.feed([{"WorkspacesChanged": workspaces_raw(ids=(OTHER_WS,), active=OTHER_WS)}])
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())
        self.assertEqual(self.watcher.cascade.hold, {})

    def test_unfloat_real_events_restore_model_and_mode(self) -> None:
        self.boot()
        self.watcher.model.modes[WS] = proto.MODE_MAX
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(self.state_ids(), ["101", "102", "500"])
        cs.clear("niri", WS)
        self.ipc.enqueued.clear()
        events = [
            opened(window_raw(101, col=0)),
            opened(window_raw(102, col=1)),
            opened(window_raw(500, col=2, focused=True)),
        ]
        cascaded, outbox = self.feed(events)
        self.assertEqual(cascaded, [])
        self.assertEqual(self.watcher.cascade.hold, {})
        groups = [sorted(key[1]) for key in self.watcher.model.columns if key[0] == WS]
        self.assertEqual(groups, [[101], [102], [500]])
        target_full = [
            a["Action"]["SetWindowWidth"]["change"]
            for _, a, ws in outbox
            if ws == WS and "SetWindowWidth" in a["Action"]
        ]
        self.assertTrue(target_full)
        self.assertTrue(all(c == {"SetProportion": 100.0} for c in target_full))

    def test_action_failure_removes_only_that_id_and_releases_hold(self) -> None:
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(self.state_ids(), ["101", "102", "500"])
        self.ipc.enqueue(
            77, proto.set_width_action(101, 100.0), "action", WS, self.watcher.selector
        )
        self.assertEqual(len(self.ipc.cascade_queue()), 5)
        self.watcher.cascade.action_failed(500)
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertEqual(len(self.ipc.normal_queue()), 1)
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertNotIn(500, self.watcher.cascade.hold)
        # Повторный вызов идемпотентен и не трогает обычные действия.
        self.watcher.cascade.action_failed(500)
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertEqual(len(self.ipc.normal_queue()), 1)
        self.ipc.enqueued.clear()
        cascaded, outbox = self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(cascaded, [])
        self.assertTrue(any("SetWindowWidth" in a["Action"] for _, a, _ in outbox))

    def test_runtime_cascade_err_does_not_disturb_model(self) -> None:
        model = lm.LayoutModel()
        model.feed(
            [{"WorkspacesChanged": workspaces_raw()}, changed([window_raw(101, floating=True)])],
            0.0,
        )
        model.set_outputs({OUTPUT: SIZE}, 0.0)
        ipc = rt.NiriIPC("unused", model)
        released: list[int] = []
        ipc.on_cascade_error = released.append
        ipc.inflight = (-500, "cascade", 0.0, WS)
        ipc._reply_line(b'{"Err":"window gone"}', 0.0, self.watcher.selector)
        self.assertEqual(released, [500])
        self.assertEqual(model.columns, {})
        self.assertEqual(model.outbox, [])

    def test_state_survives_watcher_restart(self) -> None:
        self.boot()
        self.commit((101, 102))
        self.watcher.cleanup()
        self.watcher = self.make_watcher()
        self.boot()
        self.feed([opened(window_raw(800, focused=True))])
        self.assert_cascade_actions(800)
        self.assertEqual(self.state_ids(), ["101", "102", "800"])

    # --- Findings 1–6 ---

    def test_snapshot_state_ids_held_no_actions_single_batch(self) -> None:
        """Finding 1: reconnect snapshot with state ids -> hold + floating, no actions."""
        self.boot(floating_ids=())
        self.commit((101, 102))
        events = [
            {"WorkspacesChanged": workspaces_raw()},
            changed([window_raw(101), window_raw(102, focused=True)]),
        ]
        cascaded, excluded, _ = self._process_with_excluded(events)
        self.assertEqual(cascaded, [])
        self.assertEqual(self.ipc.queue, type(self.ipc.queue)())
        self.assertEqual(self.ipc.enqueued, [])
        self.assertEqual(excluded, {101, 102})
        self.assertEqual(self.watcher.cascade.hold, {101: WS, 102: WS})
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertTrue(self.watcher.model.windows[101]["is_floating"])
        self.assertTrue(self.watcher.model.windows[102]["is_floating"])

    def test_snapshot_state_ids_held_no_actions_split_batches(self) -> None:
        """Finding 1: split WorkspacesChanged / WindowsChanged snapshot batches."""
        self.boot(floating_ids=())
        self.commit((101, 102))
        cascaded1, excluded1, _ = self._process_with_excluded(
            [{"WorkspacesChanged": workspaces_raw()}]
        )
        self.assertEqual((cascaded1, excluded1), ([], set()))
        cascaded2, excluded2, _ = self._process_with_excluded(
            [changed([window_raw(101), window_raw(102, focused=True)])]
        )
        self.assertEqual(cascaded2, [])
        self.assertEqual(excluded2, {101, 102})
        self.assertEqual(self.ipc.enqueued, [])
        self.assertEqual(self.watcher.cascade.hold, {101: WS, 102: WS})
        self.assertTrue(self.watcher.model.windows[101]["is_floating"])

    def test_state_clear_purges_queued_cascade_only(self) -> None:
        """Finding 2: state clear/hold release purges cascade queue, not normal action."""
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(len(self.ipc.cascade_queue()), 5)
        self.ipc.enqueue(
            77, proto.set_width_action(101, 100.0), "action", WS, self.watcher.selector
        )
        self.feed([closed(500), closed(101), closed(102)])
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertEqual(len(self.ipc.normal_queue()), 1)
        self.assertEqual(self.ipc.normal_queue()[0][0], 77)
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())
        self.assertEqual(self.watcher.cascade.hold, {})

    def test_reply_line_err_drops_same_token_queue_and_callbacks_once(self) -> None:
        """Finding 3 (Err): queued cascade entries for same token dropped, callback once."""
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(len(self.ipc.cascade_queue()), 5)
        # In-flight action for 500 fails; the normal action must survive.
        self.ipc.enqueue(
            77, proto.set_width_action(101, 100.0), "action", WS, self.watcher.selector
        )
        self.ipc.inflight = (-500, "cascade", 0.0, WS)
        released: list[int] = []
        self.ipc.on_cascade_error = released.append
        self.ipc._reply_line(b'{"Err":"bad window"}', 0.0, self.watcher.selector)
        self.assertEqual(released, [500])
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertEqual(len(self.ipc.normal_queue()), 1)

    def test_transport_error_drops_same_token_queue_and_callbacks_once(self) -> None:
        """Finding 3 (transport): queued cascade entries for same token dropped, once."""
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(len(self.ipc.cascade_queue()), 5)
        self.ipc.enqueue(
            77, proto.set_width_action(101, 100.0), "action", WS, self.watcher.selector
        )
        self.ipc.inflight = (-500, "cascade", 0.0, WS)
        released: list[int] = []
        self.ipc.on_cascade_error = released.append
        self.ipc._transport_error(self.watcher.selector, OSError("control EOF"))
        self.assertEqual(released, [500])
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertEqual(len(self.ipc.normal_queue()), 1)

    def test_focus_after_batch_activation_away(self) -> None:
        """Finding 4: open on ws3 + activate ws5 in same batch -> no focus."""
        self.boot()
        self.commit((101, 102))
        cascaded, _ = self.feed([opened(window_raw(510)), activated(OTHER_WS)])
        self.assertEqual(len(cascaded), 4)  # float + width + height + move, no FocusWindow
        self.assertFalse(any("FocusWindow" in a for a in cascaded))
        self.assertEqual(self.state_ids(), ["101", "102", "510"])

    def test_focus_after_batch_activation_to_new_ws(self) -> None:
        """Finding 4: open on ws5 + activate ws5 in same batch -> focus."""
        self.boot(extra=((OTHER_WS, 201),))
        self.commit((201,), ws=OTHER_WS)
        self.watcher.model.feed([activated(OTHER_WS)], 0.0)
        self.watcher.model.active_ws = WS  # simulate pre-batch focus still on ws3
        cascaded, _ = self.feed([opened(window_raw(600, ws=OTHER_WS)), activated(OTHER_WS)])
        self.assertEqual(len(cascaded), 5)
        self.assertEqual(cascaded[-1], {"FocusWindow": {"id": 600}})
        self.assertEqual(self.state_ids(OTHER_WS), ["201", "600"])

    def test_snapshot_prune_vanished_ids_and_holds(self) -> None:
        """Finding 5: WindowsChanged snapshot omits stored id -> cs.prune + hold/queue drop."""
        self.boot()
        self.commit((101, 102))
        self.feed([opened(window_raw(500, focused=True))])
        self.assertEqual(self.state_ids(), ["101", "102", "500"])
        self.ipc.enqueue(
            -500, {"Action": {"FocusWindow": {"id": 500}}}, "cascade", WS, self.watcher.selector
        )
        self.feed([changed([window_raw(101, floating=True), window_raw(102, floating=True)])])
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertEqual(self.watcher.cascade.hold, {})
        self.assertEqual(self.ipc.cascade_queue(), [])

    def test_snapshot_clear_workspace_absent_during_disconnect(self) -> None:
        """Finding 5: state for workspace absent from WorkspacesChanged snapshot cleared."""
        self.boot(extra=((OTHER_WS, 201),))
        self.commit((101, 102), ws=WS)
        self.commit((201,), ws=OTHER_WS)
        self.feed([opened(window_raw(500, focused=True))])
        self.ipc.enqueue(
            -500, {"Action": {"FocusWindow": {"id": 500}}}, "cascade", WS, self.watcher.selector
        )
        self.feed([{"WorkspacesChanged": workspaces_raw(ids=(OTHER_WS,), active=OTHER_WS)}])
        self.assertFalse(Path(cs.state_path("niri", WS)).exists())
        self.assertEqual(self.watcher.cascade.hold, {})
        self.assertEqual(self.ipc.cascade_queue(), [])
        self.assertEqual(self.state_ids(OTHER_WS), ["201"])

    def test_same_batch_open_and_close_skipped(self) -> None:
        """Finding 6: window opened and closed in one batch -> no append/hold/actions."""
        self.boot()
        self.commit((101, 102))
        cascaded, _ = self.feed([opened(window_raw(900)), closed(900)])
        self.assertEqual(cascaded, [])
        self.assertEqual(self.state_ids(), ["101", "102"])
        self.assertEqual(self.watcher.cascade.hold, {})

    def test_production_status_subprocess_no_module_error(self) -> None:
        """Finding 1/2: direct `layout_watch.py status` bootstraps scripts path."""
        result = subprocess.run(
            [sys.executable, "-B", str(NIRI / "layout_watch.py"), "status"],
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.runtime),
                "PYTHONPATH": "",
            },
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertNotIn("ModuleNotFoundError", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        payload = json.loads(result.stdout)
        self.assertIn("ok", payload)
        self.assertFalse(payload["ok"])  # нет живого вотчера во временном runtime

    def test_production_import_only_niri_dir_on_sys_path(self) -> None:
        """Finding 1/2: import с niri-каталогом в sys.path без PYTHONPATH и дублей."""
        code = (
            "import sys; "
            f"niri={str(NIRI)!r}; scripts={str(SCRIPTS)!r}; "
            "sys.path[:] = [niri] + [p for p in sys.path if p not in (niri, scripts)]; "
            "import layout_watch, layout_cascade, wm_cascade.state, wm_floating.common; "
            "assert sys.path.count(scripts) == 1"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.runtime),
                "PYTHONPATH": "",
            },
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")

    def test_effective_focus_false_unsets_active(self) -> None:
        """Finding 3: WorkspaceActivated(focused=False) -> active_ws=None, нет фокуса."""
        self.boot()
        self.commit((101, 102))
        cascaded, _ = self.feed([opened(window_raw(510)), activated(WS, focused=False)])
        self.assertEqual(len(cascaded), 4)
        self.assertFalse(any("FocusWindow" in a for a in cascaded))
        self.assertIsNone(self.watcher.model.active_ws)
        self.assertEqual(self.state_ids(), ["101", "102", "510"])

    def test_effective_focus_malformed_activation_ignored(self) -> None:
        """Finding 3: битый WorkspaceActivated (id<=0) не меняет активный стол."""
        self.boot()
        self.commit((101, 102))
        cascaded, _ = self.feed([opened(window_raw(511)), activated(0, focused=True)])
        self.assertEqual(len(cascaded), 5)
        self.assertEqual(cascaded[-1], {"FocusWindow": {"id": 511}})

    def _process_with_excluded(
        self, events: list[Any]
    ) -> tuple[list[dict[str, Any]], set[int], list[tuple[int, dict[str, Any], int]]]:
        """Call real _process_events once; return (cascade actions, held ids, outbox)."""
        self.watcher._process_events(events)
        held = set(self.watcher.cascade.hold) & set(self.watcher.model.windows)
        return self.ipc.inner(), held, list(self.watcher.model.outbox)


if __name__ == "__main__":
    unittest.main()
