"""Daemon loop, generator-backed error handling, fd reuse and signal cleanup (fake-only)."""

from __future__ import annotations

import contextlib
import errno
import os
import selectors
import signal
import sys
import unittest
from types import SimpleNamespace
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evdev import InputEvent, ecodes

from evdev_remap import daemon as daemon_module
from evdev_remap import devices
from evdev_remap.constants import (
    BTN_LEFT,
    BTN_MIDDLE,
    EXPERT_NAME,
    EXPERT_PRODUCT_ID,
    EXPERT_VENDOR_ID,
)
from evdev_remap.keyboards import KeyboardTracker
from evdev_remap.state import Modifiers

KEY = ecodes.EV_KEY
REL = ecodes.EV_REL
SYN = ecodes.EV_SYN
SUPER = ecodes.KEY_LEFTMETA
CTRL = ecodes.KEY_LEFTCTRL


def ev(ev_type: int, code: int, value: int) -> InputEvent:
    return InputEvent(0, 0, ev_type, code, value)


class FakeSelector:
    """Minimal selector recording registration order and driven by queued readiness."""

    def __init__(self, on_select=None) -> None:
        self.registered: dict[int, str] = {}
        self.log: list[tuple] = []
        self.ready: list[int] = []
        self._on_select = on_select
        self.closed = False

    def register(self, fd: int, _events: int, data: str | None = None) -> None:
        if fd in self.registered:
            raise KeyError(f"duplicate fd {fd}")
        self.registered[fd] = data or ""
        self.log.append(("register", fd, data))

    def unregister(self, fd: int) -> None:
        self.registered.pop(fd)
        self.log.append(("unregister", fd))

    def select(self, timeout=None):
        self.log.append(("select", timeout))
        ready = self.ready
        self.ready = []
        if self._on_select is not None:
            self._on_select(self)
        return [
            (SimpleNamespace(fd=fd, data=self.registered[fd]), selectors.EVENT_READ)
            for fd in ready
            if fd in self.registered
        ]

    def close(self) -> None:
        self.closed = True

    def reset(self) -> None:
        self.registered.clear()
        self.log.clear()
        self.closed = False


class LoopSource:
    """Generator-backed physical source; queue can be refilled between polls."""

    def __init__(self, log: list[str], active: tuple[int, ...] = ()) -> None:
        self.name = EXPERT_NAME
        self.phys = "usb-0000:00:14.0/input0"
        self.info = SimpleNamespace(
            vendor=EXPERT_VENDOR_ID,
            product=EXPERT_PRODUCT_ID,
            version=0x0110,
            bustype=ecodes.BUS_USB,
        )
        self.log = log
        self._active = set(active)
        self.events: list[InputEvent] = []
        self.error: OSError | None = None
        self.grabbed = False
        self.closed = False

    def capabilities(self) -> dict[int, list[int]]:
        return {KEY: [BTN_LEFT, BTN_MIDDLE, ecodes.BTN_RIGHT], REL: [ecodes.REL_X, ecodes.REL_Y]}

    def active_keys(self) -> list[int]:
        return list(self._active)

    def read(self):
        self.log.append("read")
        events = self.events
        self.events = []
        yield from events
        if self.error is not None:
            raise self.error

    def fileno(self) -> int:
        return 99

    def grab(self) -> None:
        self.log.append("grab")
        self.grabbed = True

    def ungrab(self) -> None:
        self.log.append("ungrab")
        self.grabbed = False

    def close(self) -> None:
        self.closed = True

    def write_event(self, event: InputEvent) -> None:
        raise AssertionError("physical source must not be written to")

    def syn(self) -> None:
        raise AssertionError("physical source must not be written to")


class LoopKeyboard:
    def __init__(self, fd: int, active: tuple[int, ...] = ()) -> None:
        self.fd = fd
        self.name = "USB Keyboard"
        self.phys = "usb-0000:00:14.0/input1"
        self._active = set(active)
        self.events: list[InputEvent] = []
        self.error: OSError | None = None
        self.closed = False

    def capabilities(self) -> dict[int, list[int]]:
        return {KEY: [SUPER, CTRL]}

    def active_keys(self) -> list[int]:
        return list(self._active)

    def read(self):
        events = self.events
        self.events = []
        yield from events
        if self.error is not None:
            raise self.error

    def fileno(self) -> int:
        return self.fd

    def close(self) -> None:
        self.closed = True


class FakeUInput:
    def __init__(self, log: list[str], **kwargs) -> None:
        self.phys = kwargs["phys"]
        self.written: list[InputEvent] = []
        self.syn_count = 0
        self.closed = False
        log.append(f"create:{self.phys}")

    def write_event(self, event: InputEvent) -> None:
        self.written.append(event)

    def syn(self) -> None:
        self.syn_count += 1

    def close(self) -> None:
        self.closed = True


@contextlib.contextmanager
def no_lock():
    yield


def make_daemon(
    *,
    source_active: tuple[int, ...] = (),
    kb_active: tuple[int, ...] = (SUPER, CTRL),
    tracker: Any = None,
):
    log: list[str] = []
    source = LoopSource(log, active=source_active)
    if tracker is None:
        kb = LoopKeyboard(50, active=kb_active)
        tracker = KeyboardTracker(
            list_paths=lambda _d: ["/dev/input/event50"],
            open_device=lambda _p: kb,
            rescan_interval=100.0,
        )
    uinputs: dict[str, FakeUInput] = {}

    def factory(**kwargs) -> FakeUInput:
        ui = FakeUInput(log, **kwargs)
        uinputs[ui.phys] = ui
        return ui

    daemon = daemon_module.Daemon(
        source_path="/dev/input/event2",
        tracker=tracker,
        uinput_factory=factory,
        settle_delay=0.0,
    )
    with (
        mock.patch.object(daemon_module, "check_uinput_access"),
        mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
    ):
        daemon.setup()
    return daemon, source, uinputs, log


class DaemonLoopTests(unittest.TestCase):
    def test_source_generator_oserror_breaks_loop_and_cleanup(self) -> None:
        daemon, source, uinputs, log = make_daemon()
        selector = FakeSelector(on_select=lambda sel: setattr(daemon, "_running", False))
        daemon._selector_factory = lambda: selector
        source.events = [ev(REL, ecodes.REL_X, 3), ev(SYN, ecodes.SYN_REPORT, 0)]
        source.error = OSError(errno.EIO, "device disconnected")
        selector.ready = [99]

        with self.assertLogs(daemon_module.__name__, level="ERROR") as captured:
            daemon.run()
        self.assertTrue(any("physical device disconnected" in m for m in captured.output))
        self.assertTrue(selector.closed)
        self.assertEqual(
            [(e.type, e.code, e.value) for e in uinputs["evdev-remap:mirror"].written],
            [(REL, ecodes.REL_X, 3)],
        )
        daemon.shutdown()
        self.assertIn("ungrab", log)
        self.assertTrue(source.closed)
        self.assertTrue(uinputs["evdev-remap:mirror"].closed)

    def test_keyboard_generator_oserror_drops_keyboard_and_cancels_chord(self) -> None:
        daemon, source, uinputs, _log = make_daemon()
        kb = next(iter(daemon.tracker.devices.values()))
        assert isinstance(kb, LoopKeyboard)
        selector = FakeSelector(on_select=lambda sel: setattr(daemon, "_running", False))
        daemon._selector_factory = lambda: selector

        # Start chord, then keyboard read fails during iteration.
        source.events = [ev(KEY, BTN_LEFT, 1), ev(SYN, ecodes.SYN_REPORT, 0)]
        selector.ready = [99]
        daemon.run()
        chord = uinputs["evdev-remap:chord"]
        self.assertEqual([(e.code, e.value) for e in chord.written], [(ecodes.BTN_RIGHT, 1)])

        kb.error = OSError(errno.EIO, "keyboard gone")
        selector.reset()
        daemon._running = True
        selector.ready = [50]
        daemon.run()
        self.assertTrue(kb.closed)
        self.assertEqual(daemon.tracker.devices, {})
        self.assertFalse(daemon.state.in_chord)
        self.assertEqual(
            [(e.code, e.value) for e in chord.written],
            [(ecodes.BTN_RIGHT, 1), (ecodes.BTN_RIGHT, 0)],
        )
        self.assertNotIn(50, selector.registered)
        daemon.shutdown()

    def test_fd_reuse_on_keyboard_drop_is_handled_by_selector(self) -> None:
        """A replacement keyboard reusing the same numeric fd must be polled."""
        old_kb = LoopKeyboard(50, active=(SUPER,))
        new_kb = LoopKeyboard(50, active=(SUPER,))
        new_kb.events = [ev(KEY, CTRL, 1)]

        class ReuseTracker:
            rescan_interval = 100.0

            def __init__(self) -> None:
                self.current = old_kb
                self.polls: list[list[int]] = []
                self.swapped = False
                self.inaccessible_paths: set[str] = set()

            @property
            def devices(self) -> dict[str, LoopKeyboard]:
                return {"/dev/input/event50": self.current}

            def fds(self) -> list[int]:
                return [self.current.fileno()]

            def poll_events(self, fds) -> None:
                self.polls.append(list(fds))
                if not self.swapped:
                    self.swapped = True
                    self.current.close()  # Close old fd 50 first.
                    self.current = new_kb  # New device gets same fd number.
                else:
                    for event in self.current.events:
                        if event.code == CTRL:
                            self.current._active.add(CTRL)

            def modifiers(self) -> Modifiers:
                return Modifiers(
                    super_key=SUPER in self.current._active,
                    ctrl=CTRL in self.current._active,
                )

            def rescan(self) -> bool:
                return False

            def close(self) -> None:
                self.current.close()

        tracker = ReuseTracker()
        daemon, _source, _uinputs, _log = make_daemon(tracker=tracker)
        selector = FakeSelector(on_select=lambda sel: setattr(daemon, "_running", False))
        daemon._selector_factory = lambda: selector
        selector.ready = [50]
        daemon.run()
        self.assertEqual(tracker.polls, [[50]])
        self.assertTrue(old_kb.closed)
        self.assertIs(tracker.current, new_kb)
        # Selector unregistered before poll_events and re-registered afterwards.
        self.assertIn(("unregister", 50), selector.log)
        self.assertGreater(
            selector.log.index(("unregister", 50)), selector.log.index(("register", 50, "keyboard"))
        )
        self.assertEqual(selector.log[-1], ("register", 50, "keyboard"))
        self.assertEqual(selector.registered, {99: "source", 50: "keyboard"})

        # Next readiness on the same fd delivers new keyboard's data.
        selector.reset()
        daemon._running = True
        selector.ready = [50]
        daemon.run()
        self.assertEqual(tracker.polls, [[50], [50]])
        self.assertTrue(tracker.modifiers().chord_eligible())
        daemon.shutdown()

    def test_syn_dropped_discards_until_report_and_refreshes_modifiers(self) -> None:
        daemon, source, uinputs, _log = make_daemon(source_active=(BTN_MIDDLE,))
        kb = next(iter(daemon.tracker.devices.values()))
        assert isinstance(kb, LoopKeyboard)
        kb._active = {SUPER}  # CTRL is no longer held after the drop.
        source._active = set()

        daemon.handle_physical_events(
            [
                ev(SYN, ecodes.SYN_DROPPED, 0),
                ev(KEY, BTN_LEFT, 1),  # stale: must be discarded
                ev(SYN, ecodes.SYN_REPORT, 0),
                ev(KEY, BTN_LEFT, 1),  # fresh: uses refreshed (ineligible) modifiers
            ]
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in uinputs["evdev-remap:mirror"].written],
            [(KEY, BTN_MIDDLE, 0), (KEY, BTN_LEFT, 1)],
        )
        self.assertEqual(uinputs["evdev-remap:chord"].written, [])
        daemon.shutdown()

    def test_pointer_syn_dropped_discard_persists_across_batches(self) -> None:
        daemon, _source, uinputs, _log = make_daemon()
        mirror = uinputs["evdev-remap:mirror"]

        daemon.handle_physical_events(
            [
                ev(SYN, ecodes.SYN_DROPPED, 0),
                ev(REL, ecodes.REL_X, 99),  # stale
            ]
        )
        daemon.handle_physical_events(
            [
                ev(KEY, BTN_LEFT, 1),  # still stale: discarded
                ev(SYN, ecodes.SYN_REPORT, 0),
                ev(REL, ecodes.REL_X, 7),  # fresh
            ]
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in mirror.written],
            [(REL, ecodes.REL_X, 7)],
        )
        self.assertEqual(uinputs["evdev-remap:chord"].written, [])
        daemon.shutdown()

    def test_drain_discards_pre_grab_and_replays_post_grab_events(self) -> None:
        log: list[str] = []
        source = LoopSource(log)
        source.events = [
            InputEvent(999, 900_000, REL, ecodes.REL_X, 99),  # pre-grab stale frame
            InputEvent(999, 950_000, SYN, ecodes.SYN_REPORT, 0),
            InputEvent(1000, 100_000, REL, ecodes.REL_X, 5),  # post-grab frame
            InputEvent(1000, 110_000, SYN, ecodes.SYN_REPORT, 0),
        ]
        virtuals = devices.VirtualDevices(
            source=source,
            mirror=FakeUInput(log, phys="evdev-remap:mirror"),
            chord=FakeUInput(log, phys="evdev-remap:chord"),
        )
        empty_tracker = KeyboardTracker(list_paths=lambda _d: [])
        daemon = daemon_module.Daemon(source_path="/dev/input/event2", tracker=empty_tracker)
        with (
            mock.patch.object(daemon_module.time, "time", return_value=1000.0),
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "create_virtual_devices", return_value=virtuals),
        ):
            daemon.setup()
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(REL, ecodes.REL_X, 5)],
        )
        daemon.shutdown()

    def _setup_with_drain(self, events: list[InputEvent], active: tuple[int, ...] = ()):
        log: list[str] = []
        source = LoopSource(log, active=active)
        source.events = events
        virtuals = devices.VirtualDevices(
            source=source,
            mirror=FakeUInput(log, phys="evdev-remap:mirror"),
            chord=FakeUInput(log, phys="evdev-remap:chord"),
        )
        daemon = daemon_module.Daemon(
            source_path="/dev/input/event2",
            tracker=KeyboardTracker(list_paths=lambda _d: []),
        )
        with (
            mock.patch.object(daemon_module.time, "time", return_value=1000.0),
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "create_virtual_devices", return_value=virtuals),
        ):
            daemon.setup()
        return daemon, source, virtuals

    def test_post_grab_press_not_suppressed_by_active_keys_seed(self) -> None:
        daemon, _source, virtuals = self._setup_with_drain(
            [
                InputEvent(999, 900_000, REL, ecodes.REL_X, 99),
                InputEvent(999, 900_000, SYN, ecodes.SYN_REPORT, 0),
                InputEvent(1000, 0, KEY, BTN_LEFT, 1),  # grab time boundary
                InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
            ],
            active=(BTN_LEFT,),  # active_keys already includes the post-grab press
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(KEY, BTN_LEFT, 1)],
        )
        self.assertIn(BTN_LEFT, daemon.state._buttons_down)
        self.assertIn(BTN_LEFT, daemon.state._mirrored_down)
        daemon.handle_physical_events([ev(KEY, BTN_LEFT, 0), ev(SYN, ecodes.SYN_REPORT, 0)])
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(KEY, BTN_LEFT, 1), (KEY, BTN_LEFT, 0)],
        )
        self.assertNotIn(BTN_LEFT, daemon.state._buttons_down)
        daemon.shutdown()

    def test_pre_held_button_and_post_grab_release_behavior(self) -> None:
        # Released during drain: active_keys no longer holds it, replay forwards release.
        daemon, _source, virtuals = self._setup_with_drain(
            [
                InputEvent(1000, 0, KEY, BTN_MIDDLE, 0),
                InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
            ],
            active=(),
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(KEY, BTN_MIDDLE, 0)],
        )
        self.assertEqual(daemon.state._buttons_down, set())
        daemon.shutdown()

        # Still held at drain end: seeded, so its later release is forwarded once.
        daemon2, _source2, virtuals2 = self._setup_with_drain([], active=(BTN_MIDDLE,))
        self.assertEqual(virtuals2.mirror.written, [])
        self.assertIn(BTN_MIDDLE, daemon2.state._buttons_down)
        daemon2.handle_physical_events([ev(KEY, BTN_MIDDLE, 0), ev(SYN, ecodes.SYN_REPORT, 0)])
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals2.mirror.written],
            [(KEY, BTN_MIDDLE, 0)],
        )
        daemon2.shutdown()

    def test_drain_preserves_post_grab_frames_and_syn_dropped(self) -> None:
        daemon, _source, virtuals = self._setup_with_drain(
            [
                InputEvent(999, 0, REL, ecodes.REL_X, 99),
                InputEvent(999, 0, SYN, ecodes.SYN_REPORT, 0),
                InputEvent(1000, 0, REL, ecodes.REL_X, 1),
                InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
                InputEvent(1000, 10_000, REL, ecodes.REL_X, 2),
                InputEvent(1000, 10_000, SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(REL, ecodes.REL_X, 1), (REL, ecodes.REL_X, 2)],
        )
        self.assertEqual(virtuals.mirror.syn_count, 2)
        daemon.shutdown()

        daemon2, _source2, virtuals2 = self._setup_with_drain(
            [
                InputEvent(1000, 0, SYN, ecodes.SYN_DROPPED, 0),
                InputEvent(1000, 0, REL, ecodes.REL_X, 99),  # discarded until report
                InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
                InputEvent(1000, 10_000, REL, ecodes.REL_X, 3),
                InputEvent(1000, 10_000, SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals2.mirror.written],
            [(REL, ecodes.REL_X, 3)],
        )
        self.assertEqual(virtuals2.mirror.syn_count, 1)
        self.assertFalse(daemon2._pointer_discard)
        daemon2.shutdown()

    def test_drain_cutoff_boundary_uses_exact_grab_time(self) -> None:
        daemon, _source, virtuals = self._setup_with_drain(
            [
                InputEvent(999, 999_999, REL, ecodes.REL_X, 99),  # < 1000.0: dropped
                InputEvent(999, 999_999, SYN, ecodes.SYN_REPORT, 0),
                InputEvent(1000, 0, REL, ecodes.REL_X, 7),  # == 1000.0: kept
                InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(REL, ecodes.REL_X, 7)],
        )
        self.assertEqual(virtuals.mirror.syn_count, 1)
        daemon.shutdown()

    def test_press_after_drain_return_is_not_seeded(self) -> None:
        class PressAfterDrainSource(LoopSource):
            def read(self):
                self.log.append("read")
                events = self.events
                self.events = []
                yield from events
                if not events:
                    # Press lands right after drain's final EAGAIN, i.e. after
                    # the old post-drain active_keys() sample point.
                    self._active.add(BTN_LEFT)
                    raise BlockingIOError(errno.EAGAIN, "no events")

        log: list[str] = []
        source = PressAfterDrainSource(log)
        virtuals = devices.VirtualDevices(
            source=source,
            mirror=FakeUInput(log, phys="evdev-remap:mirror"),
            chord=FakeUInput(log, phys="evdev-remap:chord"),
        )
        daemon = daemon_module.Daemon(
            source_path="/dev/input/event2",
            tracker=KeyboardTracker(list_paths=lambda _d: []),
        )
        with (
            mock.patch.object(daemon_module.time, "time", return_value=1000.0),
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "create_virtual_devices", return_value=virtuals),
        ):
            daemon.setup()
        self.assertNotIn(BTN_LEFT, daemon.state._buttons_down)
        self.assertNotIn(BTN_LEFT, daemon.state._mirrored_down)
        self.assertEqual(virtuals.mirror.written, [])
        # Queued press arrives on the first main-loop read and must be forwarded.
        daemon.handle_physical_events([ev(KEY, BTN_LEFT, 1), ev(SYN, ecodes.SYN_REPORT, 0)])
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(KEY, BTN_LEFT, 1)],
        )
        daemon.shutdown()

    def test_pre_held_release_during_drain_clears_seeded_state(self) -> None:
        class ReleaseDuringDrainSource(LoopSource):
            def read(self):
                self.log.append("read")
                events = self.events
                self.events = []
                yield from events
                if events:
                    self._active.discard(BTN_MIDDLE)

        log: list[str] = []
        source = ReleaseDuringDrainSource(log, active=(BTN_MIDDLE,))
        source.events = [
            InputEvent(1000, 0, KEY, BTN_MIDDLE, 0),
            InputEvent(1000, 0, SYN, ecodes.SYN_REPORT, 0),
        ]
        virtuals = devices.VirtualDevices(
            source=source,
            mirror=FakeUInput(log, phys="evdev-remap:mirror"),
            chord=FakeUInput(log, phys="evdev-remap:chord"),
        )
        daemon = daemon_module.Daemon(
            source_path="/dev/input/event2",
            tracker=KeyboardTracker(list_paths=lambda _d: []),
        )
        with (
            mock.patch.object(daemon_module.time, "time", return_value=1000.0),
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "create_virtual_devices", return_value=virtuals),
        ):
            daemon.setup()
        self.assertEqual(
            [(e.type, e.code, e.value) for e in virtuals.mirror.written],
            [(KEY, BTN_MIDDLE, 0)],
        )
        self.assertEqual(daemon.state._buttons_down, set())
        self.assertEqual(daemon.state._mirrored_down, set())
        daemon.shutdown()

    def test_setup_drain_oserror_is_access_error(self) -> None:
        log: list[str] = []
        source = LoopSource(log)
        source.events = [ev(REL, ecodes.REL_X, 1)]
        source.error = OSError(errno.EIO, "disconnected during drain")
        virtuals = devices.VirtualDevices(
            source=source,
            mirror=FakeUInput(log, phys="evdev-remap:mirror"),
            chord=FakeUInput(log, phys="evdev-remap:chord"),
        )
        empty_tracker = KeyboardTracker(list_paths=lambda _d: [])
        daemon = daemon_module.Daemon(source_path="/dev/input/event2", tracker=empty_tracker)
        with (
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "create_virtual_devices", return_value=virtuals),
            self.assertRaises(devices.DeviceAccessError),
        ):
            daemon.setup()
        daemon.shutdown()
        self.assertIn("grab", log)
        self.assertIn("ungrab", log)
        self.assertTrue(source.closed)
        self.assertTrue(virtuals.mirror.closed)
        self.assertTrue(virtuals.chord.closed)


class MainTests(unittest.TestCase):
    def test_main_reports_uinput_oserror_without_traceback(self) -> None:
        source = LoopSource([])
        kb = LoopKeyboard(50, active=(SUPER, CTRL))
        empty_tracker = KeyboardTracker(
            list_paths=lambda _d: [],
            open_device=lambda _p: kb,
        )
        with (
            mock.patch.object(daemon_module, "instance_lock", no_lock),
            mock.patch.object(daemon_module, "check_uinput_access"),
            mock.patch.object(daemon_module, "find_physical_expert", return_value=source),
            mock.patch.object(daemon_module, "KeyboardTracker", return_value=empty_tracker),
            mock.patch.object(
                daemon_module, "create_virtual_devices", side_effect=OSError("no uinput")
            ),
            self.assertLogs(daemon_module.__name__, level="ERROR") as captured,
        ):
            self.assertEqual(daemon_module.main([]), 1)
        self.assertTrue(any("startup failed" in m for m in captured.output))
        self.assertTrue(source.closed)
        self.assertFalse(source.grabbed)

    def test_main_restores_signal_handlers_and_shuts_down(self) -> None:
        before_term = signal.getsignal(signal.SIGTERM)
        before_int = signal.getsignal(signal.SIGINT)
        created: list[Any] = []

        class SignalFakeDaemon:
            def __init__(self, **_kwargs) -> None:
                self._running = True
                self.shutdown_called = False
                created.append(self)

            def setup(self) -> None:
                pass

            def run(self) -> None:
                handler = signal.getsignal(signal.SIGTERM)
                assert callable(handler)
                handler(signal.SIGTERM, None)

            def shutdown(self) -> None:
                self.shutdown_called = True

        with (
            mock.patch.object(daemon_module, "instance_lock", no_lock),
            mock.patch.object(daemon_module, "Daemon", SignalFakeDaemon),
        ):
            self.assertEqual(daemon_module.main([]), 0)
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].shutdown_called)
        self.assertEqual(signal.getsignal(signal.SIGTERM), before_term)
        self.assertEqual(signal.getsignal(signal.SIGINT), before_int)


if __name__ == "__main__":
    unittest.main()
