#!/usr/bin/env python3
"""Offline tests for Qtile cascade toggle, new-window and client-killed hooks."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

CONFIG = Path(__file__).resolve().parents[2] / "qtile"
SCRIPTS = Path(__file__).resolve().parents[1]
for path in (str(SCRIPTS), str(CONFIG)):
    if path not in sys.path:
        sys.path.insert(0, path)

import common  # ty: ignore[import-not-found]
import wm_cascade.state as cs
import wm_floating.common as wf

SCREEN_W, SCREEN_H = 1920, 1080
CENTER_W = round(wf.FLOAT_SCALE * SCREEN_W)
CENTER_H = round(wf.FLOAT_SCALE * SCREEN_H)
CENTER_X = (SCREEN_W - CENTER_W) // 2
CENTER_Y = (SCREEN_H - CENTER_H) // 2


class FakeScreen:
    def __init__(self, x=0, y=0, width=SCREEN_W, height=SCREEN_H):
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class FakeGroup:
    def __init__(self, name, screen, qtile_obj):
        self.name = name
        self.screen = screen
        self.qtile = qtile_obj
        self.windows = []
        self.focused = None
        self.layout_all_calls = 0

    def focus(self, win, warp=True, force=False):
        self.focused = win
        win.focused = True
        self.qtile.current_window = win
        self.layout_all_calls += 1

    def layout_all(self, warp=False):
        self.layout_all_calls += 1


class FakeLayout:
    def __init__(self):
        self.next_calls = 0

    def next(self):
        self.next_calls += 1


class FakeQtile:
    def __init__(self, group):
        self.current_group = group
        self.current_screen = group.screen
        self.current_window = None
        self.current_layout = FakeLayout()
        self.config = SimpleNamespace(floating_layout=SimpleNamespace(border_width=0))
        self.call_later_calls = []

    def call_later(self, delay, func):
        self.call_later_calls.append((delay, func))


class FakeWindow:
    def __init__(
        self,
        wid,
        qtile_obj,
        group=None,
        wm_class=("Alacritty", "alacritty"),
        name="window",
        floating=False,
        fullscreen=False,
    ):
        self.wid = wid
        self.qtile = qtile_obj
        self.group = group
        self.wm_class = wm_class
        self.name = name
        self.floating = floating
        self.fullscreen = fullscreen
        self.defunct = False
        self.borderwidth = 0
        self.size = (0, 0)
        self.position = (0, 0)
        self.front = False
        self.focused = False
        self.fail_on = None
        self.calls = []
        if group is not None:
            group.windows.append(self)

    def get_wm_class(self):
        return list(self.wm_class)

    def info(self):
        return {"name": self.name}

    def _fail(self, action):
        if self.fail_on == action:
            raise RuntimeError(f"injected failure: {action}")

    def enable_floating(self):
        self._fail("enable_floating")
        self.calls.append("enable_floating")
        self.floating = True

    def disable_floating(self):
        self._fail("disable_floating")
        self.calls.append("disable_floating")
        self.floating = False

    def set_size_floating(self, w, h):
        self._fail("set_size_floating")
        self.calls.append("set_size_floating")
        self.size = (w, h)

    def set_position_floating(self, x, y):
        self._fail("set_position_floating")
        self.calls.append("set_position_floating")
        self.position = (x, y)

    def bring_to_front(self):
        self._fail("bring_to_front")
        self.calls.append("bring_to_front")
        self.front = True

    def focus(self, warp=True):
        self.calls.append("focus")
        self.focused = True


class QtileCascadeTest(unittest.TestCase):
    """Exercise the real Qtile handlers with fake windows and a private state dir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="qtile-cascade-test-"))
        self.runtime = self.tmp / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.saved_xdg = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = str(self.runtime)
        self.screen = FakeScreen()
        self.qtile = FakeQtile(FakeGroup("1", self.screen, None))
        self.qtile.current_group.qtile = self.qtile
        self.group = self.qtile.current_group
        self.session = common._QTILE_SESSION

    def tearDown(self):
        if self.saved_xdg is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = self.saved_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_window(self, wid, group=None, **kwargs):
        """Create a fake managed window on the given group (default: current)."""
        return FakeWindow(wid, self.qtile, group=group or self.group, **kwargs)

    def state(self, group=None):
        """Load the cascade state file for a group."""
        return cs.load_state("qtile", (group or self.group).name)

    def test_active_state_new_window_floats_centered_focused_top_and_appends(self):
        first = self.make_window(0x1001)
        second = self.make_window(0x1002)
        common.toggle_floating_all_now(self.qtile)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(second.wid)])

        new = self.make_window(0x1003, name="new window")
        common.cascade_client_managed(new)

        self.assertTrue(new.floating)
        self.assertEqual(new.size, (CENTER_W, CENTER_H))
        self.assertEqual(new.position, (CENTER_X, CENTER_Y))
        self.assertTrue(new.front)
        self.assertTrue(new.focused)
        self.assertIs(self.group.focused, new)
        self.assertIs(self.qtile.current_window, new)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(second.wid), str(new.wid)])

    def test_excluded_fullscreen_and_terminator_skipped(self):
        first = self.make_window(0x2001)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        excluded = self.make_window(0x2002, wm_class=("pinentry", "pinentry"))
        fullscreen = self.make_window(0x2003, fullscreen=True)
        terminator = self.make_window(0x2004, wm_class=("Terminator", "terminator"))

        for win in (excluded, fullscreen, terminator):
            common.cascade_client_managed(win)
            self.assertFalse(win.floating)
            self.assertFalse(win.front)
            self.assertNotIn(str(win.wid), self.state()["ids"])

        # Terminator keeps its dedicated 75% hook; in an active cascade it also
        # gets top/focus and its id appended by that hook (cascade hook skips it).
        common.float_terminator_uniform(terminator)
        self.assertTrue(terminator.floating)
        self.assertEqual(terminator.size, (CENTER_W, CENTER_H))
        self.assertEqual(terminator.position, (CENTER_X, CENTER_Y))
        self.assertTrue(terminator.front)
        self.assertTrue(terminator.focused)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(terminator.wid)])
        common.float_terminator_uniform(terminator)  # повторный вызов не дублирует id
        self.assertEqual(self.state()["ids"], [str(first.wid), str(terminator.wid)])

        fullscreen_terminator = self.make_window(
            0x2005, wm_class=("Terminator", "terminator"), fullscreen=True
        )
        common.float_terminator_uniform(fullscreen_terminator)
        self.assertNotIn(str(fullscreen_terminator.wid), self.state()["ids"])

    def test_inactive_other_session_and_other_group_skipped(self):
        first = self.make_window(0x3001)
        cs.commit("qtile", self.group.name, [first.wid], session="qtile-old-session")
        stale = self.make_window(0x3002)
        common.cascade_client_managed(stale)
        self.assertFalse(stale.floating)
        self.assertNotIn(str(stale.wid), self.state()["ids"])

        cs.clear("qtile", self.group.name)
        other_group = FakeGroup("3", self.screen, self.qtile)
        other_first = self.make_window(0x3003, group=other_group)
        cs.commit("qtile", other_group.name, [other_first.wid], session=self.session)
        on_current = self.make_window(0x3004)
        common.cascade_client_managed(on_current)
        self.assertFalse(on_current.floating)
        self.assertIsNone(other_group.focused)

    def test_non_current_group_does_not_steal_focus(self):
        other_group = FakeGroup("2", self.screen, self.qtile)
        other_first = self.make_window(0x4002, group=other_group)
        cs.commit("qtile", other_group.name, [other_first.wid], session=self.session)
        new = self.make_window(0x4003, group=other_group, name="background")

        common.cascade_client_managed(new)

        self.assertTrue(new.floating)
        self.assertEqual(new.size, (CENTER_W, CENTER_H))
        self.assertEqual(new.position, (CENTER_X, CENTER_Y))
        self.assertTrue(new.front)
        self.assertFalse(new.focused)
        self.assertIsNone(other_group.focused)
        self.assertIs(self.qtile.current_group, self.group)
        other_state = cs.load_state("qtile", other_group.name) or {}
        self.assertEqual(other_state["ids"], [str(other_first.wid), str(new.wid)])
        self.assertIsNone(self.state())

    def test_client_killed_prunes_then_clears(self):
        first = self.make_window(0x5001)
        second = self.make_window(0x5002)
        cs.commit("qtile", self.group.name, [first.wid, second.wid], session=self.session)

        common.cascade_client_killed(second)
        self.assertEqual(self.state()["ids"], [str(first.wid)])

        common.cascade_client_killed(first)
        self.assertIsNone(self.state())
        self.assertFalse(Path(cs.state_path("qtile", self.group.name)).exists())

    def test_client_killed_ignores_other_session_and_unknown_id(self):
        first = self.make_window(0x5101)
        cs.commit("qtile", self.group.name, [first.wid], session="qtile-old-session")
        common.cascade_client_killed(first)
        self.assertEqual(self.state()["ids"], [str(first.wid)])

    def test_toggle_direction_active_state_unfloats_all_including_new(self):
        first = self.make_window(0x6001, floating=True)
        second = self.make_window(0x6002, floating=True)
        cs.commit("qtile", self.group.name, [first.wid, second.wid], session=self.session)
        # Все окна уже плавают, но запись каскада активна → второй клик раз floater'ит всё.
        opened = self.make_window(0x6003, floating=True)
        common.cascade_client_managed(opened)
        self.assertTrue(opened.floating)
        self.assertIn(str(opened.wid), self.state()["ids"])

        common.toggle_floating_all_now(self.qtile)

        for win in (first, second, opened):
            self.assertFalse(win.floating)
        self.assertIsNone(self.state())

    def test_toggle_direction_legacy_and_stale_state_cleanup(self):
        first = self.make_window(0x7001, floating=True)
        second = self.make_window(0x7002, floating=True)
        # Без active state и при всех плавающих — прежнее правило: убрать плавание.
        common.toggle_floating_all_now(self.qtile)
        self.assertFalse(first.floating)
        self.assertFalse(second.floating)

        # Старое состояние другой сессии не мешает legacy-каскаду и перезаписывается.
        cs.commit("qtile", self.group.name, [0xDEAD], session="qtile-old-session")
        common.toggle_floating_all_now(self.qtile)
        self.assertTrue(first.floating)
        self.assertTrue(second.floating)
        self.assertEqual(self.state()["session"], self.session)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(second.wid)])

    def test_toggle_failure_clears_state_and_restores_floating(self):
        first = self.make_window(0x8001)
        second = self.make_window(0x8002)
        second.fail_on = "set_size_floating"

        with self.assertRaises(RuntimeError):
            common.toggle_floating_all_now(self.qtile)

        self.assertFalse(first.floating)
        self.assertFalse(second.floating)
        self.assertIsNone(self.state())

    def test_existing_toggle_geometry_order_and_active_preserved(self):
        first = self.make_window(0x9001)
        second = self.make_window(0x9002)
        excluded = self.make_window(0x9003, wm_class=("flameshot", "flameshot"))
        fullscreen = self.make_window(0x9004, fullscreen=True)
        self.qtile.current_window = second

        common.toggle_floating_all_now(self.qtile)

        ordered = [first, second]
        expected = wf.cascade_geometry(
            {"x": 0, "y": 0, "width": SCREEN_W, "height": SCREEN_H}, len(ordered)
        )
        for win, (width, height, x, y) in zip(ordered, expected):
            self.assertTrue(win.floating)
            self.assertEqual(win.size, (width, height))
            self.assertEqual(win.position, (x, y))
        self.assertTrue(second.front)
        self.assertFalse(excluded.floating)
        self.assertFalse(fullscreen.floating)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(second.wid)])

        common.toggle_floating_all_now(self.qtile)
        self.assertFalse(first.floating)
        self.assertFalse(second.floating)
        self.assertIsNone(self.state())

    def test_wayland_deferred_configure_and_focus(self):
        first = self.make_window(0xA001)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        new = self.make_window(0xA002)
        with mock.patch.object(common, "IS_WAYLAND", True):
            common.cascade_client_managed(new)
        self.assertEqual(len(self.qtile.call_later_calls), 1)
        delay, callback = self.qtile.call_later_calls[0]
        self.assertGreater(delay, 0)
        self.assertFalse(new.focused)  # фокус отложен до configure
        callback()
        self.assertEqual(new.size, (CENTER_W, CENTER_H))
        self.assertEqual(new.position, (CENTER_X, CENTER_Y))
        self.assertTrue(new.front)
        self.assertTrue(new.focused)

    def test_wayland_deferred_callback_skips_when_cascade_cleared(self):
        first = self.make_window(0xA011)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        new = self.make_window(0xA012)
        with mock.patch.object(common, "IS_WAYLAND", True):
            common.cascade_client_managed(new)
        _, callback = self.qtile.call_later_calls[0]

        # Второй клик до configure снимает каскад: колбэк не должен ничего менять.
        common.toggle_floating_all_now(self.qtile)
        new.size = (7, 8)
        new.position = (5, 6)
        new.focused = False
        self.group.focused = None
        callback()
        self.assertFalse(new.floating)
        self.assertEqual(new.size, (7, 8))
        self.assertEqual(new.position, (5, 6))
        self.assertFalse(new.focused)
        self.assertIsNone(self.group.focused)
        self.assertIsNone(self.state())

    def test_wayland_deferred_callback_skips_recreated_state(self):
        first = self.make_window(0xA015)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        new = self.make_window(0xA016)
        with mock.patch.object(common, "IS_WAYLAND", True):
            common.cascade_client_managed(new)
        _, callback = self.qtile.call_later_calls[0]

        # Каскад выключили и сразу включили заново с тем же session/ids:
        # новый файл состояния имеет другой inode — старый колбэк не должен срабатывать.
        cs.clear("qtile", self.group.name)
        cs.commit("qtile", self.group.name, [first.wid, new.wid], session=self.session)
        new.size = (7, 8)
        new.position = (5, 6)
        new.focused = False
        self.group.focused = None
        callback()
        self.assertEqual(new.size, (7, 8))
        self.assertEqual(new.position, (5, 6))
        self.assertFalse(new.focused)
        self.assertIsNone(self.group.focused)

    def test_wayland_deferred_callback_swallows_errors(self):
        first = self.make_window(0xA021)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        new = self.make_window(0xA022)
        with mock.patch.object(common, "IS_WAYLAND", True):
            common.cascade_client_managed(new)
        _, callback = self.qtile.call_later_calls[0]
        new.fail_on = "set_size_floating"
        callback()  # не должен пробросить RuntimeError в цикл событий
        self.assertIn(str(new.wid), self.state()["ids"])

    def test_toggle_clears_active_state_when_no_eligible_windows(self):
        first = self.make_window(0xD001)
        second = self.make_window(0xD002)
        cs.commit("qtile", self.group.name, [first.wid, second.wid], session=self.session)

        # Все окна каскада стали исключёнными/fullscreen: второй клик убирает состояние.
        first.wm_class = ("flameshot", "flameshot")
        second.fullscreen = True
        common.toggle_floating_all_now(self.qtile)
        self.assertIsNone(self.state())
        self.assertFalse(Path(cs.state_path("qtile", self.group.name)).exists())

        # Пустая группа: снимаем только состояние текущей сессии.
        cs.commit("qtile", self.group.name, [0xD003], session=self.session)
        self.group.windows.clear()
        common.toggle_floating_all_now(self.qtile)
        self.assertIsNone(self.state())

        cs.commit("qtile", self.group.name, [0xDEAD], session="qtile-old-session")
        common.toggle_floating_all_now(self.qtile)
        self.assertEqual(self.state()["ids"], [str(0xDEAD)])

    def test_terminator_during_cascade_centered_focused_top(self):
        first = self.make_window(0xE001)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        terminator = self.make_window(0xE002, wm_class=("Terminator", "terminator"))
        expected = wf.float_geometry(
            {"x": self.screen.x, "y": self.screen.y, "width": SCREEN_W, "height": SCREEN_H}
        )

        # Порядок хуков Qtile: выделенный rule → каскадный хук.
        common.float_terminator_uniform(terminator)
        common.cascade_client_managed(terminator)
        self.assertTrue(terminator.floating)
        self.assertEqual((*terminator.size, *terminator.position), expected)
        self.assertEqual(terminator.size, (CENTER_W, CENTER_H))
        self.assertEqual(terminator.position, (CENTER_X, CENTER_Y))
        self.assertTrue(terminator.front)
        self.assertTrue(terminator.focused)
        self.assertIs(self.group.focused, terminator)
        self.assertIs(self.qtile.current_window, terminator)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(terminator.wid)])

    def test_terminator_close_prunes_then_clears_and_disables_interception(self):
        first = self.make_window(0xE031)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        terminator = self.make_window(0xE032, wm_class=("Terminator", "terminator"))
        common.float_terminator_uniform(terminator)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(terminator.wid)])

        common.cascade_client_killed(first)
        self.assertEqual(self.state()["ids"], [str(terminator.wid)])

        common.cascade_client_killed(terminator)
        self.assertIsNone(self.state())

        # После закрытия последнего id каскад неактивен: новые окна не перехватываются.
        new = self.make_window(0xE033, name="after cascade")
        common.cascade_client_managed(new)
        common.float_terminator_uniform(new)
        self.assertFalse(new.floating)
        self.assertIsNone(self.state())

    def test_terminator_failure_does_not_append_or_clear_state(self):
        first = self.make_window(0xE041)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        broken = self.make_window(0xE042, wm_class=("Terminator", "terminator"))
        broken.fail_on = "set_size_floating"

        common.float_terminator_uniform(broken)
        self.assertEqual(self.state()["ids"], [str(first.wid)])
        self.assertEqual(self.state()["session"], self.session)

    def test_terminator_outside_cascade_keeps_dedicated_rule(self):
        terminator = self.make_window(0xE011, wm_class=("Terminator", "terminator"))
        common.float_terminator_uniform(terminator)
        self.assertTrue(terminator.floating)
        self.assertEqual(terminator.size, (CENTER_W, CENTER_H))
        self.assertEqual(terminator.position, (CENTER_X, CENTER_Y))
        self.assertFalse(terminator.front)
        self.assertFalse(terminator.focused)
        self.assertIsNone(self.state())

    def test_wayland_terminator_deferred_callback_respects_cascade_state(self):
        first = self.make_window(0xE021)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        terminator = self.make_window(0xE022, wm_class=("Terminator", "terminator"))
        with mock.patch.object(common, "IS_WAYLAND", True):
            common.float_terminator_uniform(terminator)
        self.assertEqual(self.state()["ids"], [str(first.wid), str(terminator.wid)])
        _, callback = self.qtile.call_later_calls[0]
        common.toggle_floating_all_now(self.qtile)
        terminator.size = (5, 6)
        terminator.position = (3, 4)
        terminator.focused = False
        callback()
        self.assertEqual(terminator.size, (5, 6))
        self.assertEqual(terminator.position, (3, 4))
        self.assertFalse(terminator.focused)

    def test_new_window_failure_does_not_crash_hook(self):
        first = self.make_window(0xC001)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        broken = self.make_window(0xC002)
        broken.fail_on = "set_size_floating"

        common.cascade_client_managed(broken)
        self.assertFalse(broken.floating)

        common.cascade_client_managed(object())
        common.cascade_client_killed(object())
        self.assertEqual(self.state()["ids"], [str(first.wid)])

    def test_idempotent_second_managed_call(self):
        first = self.make_window(0xB001)
        cs.commit("qtile", self.group.name, [first.wid], session=self.session)
        new = self.make_window(0xB002)
        common.cascade_client_managed(new)
        new.position = (10, 20)
        new.size = (100, 100)
        common.cascade_client_managed(new)
        self.assertEqual(new.position, (10, 20))
        self.assertEqual(new.size, (100, 100))
        self.assertEqual(self.state()["ids"], [str(first.wid), str(new.wid)])

    def test_alt_tab_cascade_cycles_all_floating_and_wraps(self):
        first = self.make_window(0xD001, floating=True)
        second = self.make_window(0xD002, floating=True)
        third = self.make_window(0xD003, floating=True)
        cs.commit(
            "qtile", self.group.name, [first.wid, second.wid, third.wid], session=self.session
        )
        self.qtile.current_window = first

        common.alt_tab_next(self.qtile)
        self.assertIs(self.qtile.current_window, second)
        self.assertIs(self.group.focused, second)
        self.assertTrue(second.front)
        self.assertFalse(first.front)
        self.assertIn("bring_to_front", second.calls)

        common.alt_tab_next(self.qtile)
        self.assertIs(self.qtile.current_window, third)
        self.assertTrue(third.front)

        common.alt_tab_next(self.qtile)
        self.assertIs(self.qtile.current_window, first)
        self.assertTrue(first.front)
        self.assertEqual(self.qtile.current_layout.next_calls, 0)

    def test_alt_tab_cascade_ignores_non_cascade_windows(self):
        first = self.make_window(0xD101, floating=True)
        second = self.make_window(0xD102, floating=True)
        cs.commit("qtile", self.group.name, [first.wid, second.wid], session=self.session)
        fullscreen = self.make_window(0xD103, floating=True, fullscreen=True)
        self.qtile.current_window = second

        common.alt_tab_next(self.qtile)
        self.assertIs(self.qtile.current_window, first)
        self.assertTrue(first.front)
        self.assertFalse(fullscreen.front)

    def test_alt_tab_cascade_swallows_raise_failure(self):
        first = self.make_window(0xD201, floating=True)
        second = self.make_window(0xD202, floating=True)
        second.fail_on = "bring_to_front"
        cs.commit("qtile", self.group.name, [first.wid, second.wid], session=self.session)
        self.qtile.current_window = first

        common.alt_tab_next(self.qtile)
        self.assertIs(self.qtile.current_window, second)
        self.assertFalse(second.front)

    def test_alt_tab_cascade_empty_or_missing_state_is_safe(self):
        cs.commit("qtile", self.group.name, [0xD301], session=self.session)
        common.alt_tab_next(self.qtile)
        self.assertEqual(self.qtile.current_layout.next_calls, 1)

        common.alt_tab_next(self.qtile)
        self.assertEqual(self.qtile.current_layout.next_calls, 2)

    def test_alt_tab_non_cascade_keeps_layout_next(self):
        first = self.make_window(0xD401)
        second = self.make_window(0xD402)
        self.qtile.current_window = first

        common.alt_tab_next(self.qtile)
        self.assertEqual(self.qtile.current_layout.next_calls, 1)
        self.assertFalse(first.front)
        self.assertFalse(second.front)
        self.assertIs(self.qtile.current_window, first)


if __name__ == "__main__":
    unittest.main()
