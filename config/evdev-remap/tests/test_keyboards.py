"""Tests for read-only keyboard discovery and modifier aggregation."""

from __future__ import annotations

import errno
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evdev import InputEvent, ecodes

from evdev_remap.constants import (
    CHORD_NAME,
    CHORD_PHYS,
    MIRROR_NAME,
    MIRROR_PHYS,
)
from evdev_remap.keyboards import KeyboardTracker, open_keyboard
from evdev_remap.state import ChordState, Modifiers

KEY = ecodes.EV_KEY
SYN = ecodes.EV_SYN
SUPER = ecodes.KEY_LEFTMETA
CTRL = ecodes.KEY_LEFTCTRL


class FakeKeyboard:
    """Read-only fake input device; deliberately has no grab/ungrab methods."""

    def __init__(
        self,
        fd: int,
        *,
        name: str = "USB Keyboard",
        phys: str = "usb-0000:00:14.0/input1",
        active: tuple[int, ...] = (),
        events: tuple[InputEvent, ...] = (),
        caps: tuple[int, ...] | None = None,
        error_on_iteration: OSError | None = None,
    ) -> None:
        self.fd = fd
        self.name = name
        self.phys = phys
        self._active = set(active)
        self._events = list(events)
        self._caps = list(caps if caps is not None else [SUPER, CTRL, ecodes.KEY_A])
        self._error_on_iteration = error_on_iteration
        self.closed = False

    def capabilities(self) -> dict[int, list[int]]:
        return {KEY: list(self._caps), ecodes.EV_REL: [ecodes.REL_X]}

    def active_keys(self) -> list[int]:
        return list(self._active)

    def read(self):
        """Generator matching evdev.InputDevice.read()."""
        events = self._events
        self._events = []
        yield from events
        if self._error_on_iteration is not None:
            raise self._error_on_iteration

    def fileno(self) -> int:
        return self.fd

    def close(self) -> None:
        self.closed = True


def key_event(code: int, value: int) -> InputEvent:
    return InputEvent(0, 0, KEY, code, value)


def make_tracker(devices: dict[str, FakeKeyboard], paths: list[str]) -> KeyboardTracker:
    return KeyboardTracker(
        list_paths=lambda _dir: list(paths),
        open_device=lambda path: devices[path],
    )


def write_sysfs_caps(sysfs_dir: str, node: str, key_caps: str, ev_caps: str = "120013") -> None:
    caps = os.path.join(sysfs_dir, node, "device", "capabilities")
    os.makedirs(caps, exist_ok=True)
    with open(os.path.join(caps, "ev"), "w", encoding="utf-8") as handle:
        handle.write(ev_caps + "\n")
    with open(os.path.join(caps, "key"), "w", encoding="utf-8") as handle:
        handle.write(key_caps + "\n")


class KeyboardTrackerTests(unittest.TestCase):
    def test_initial_active_keys_and_modifier_release(self) -> None:
        kb = FakeKeyboard(10, active=(SUPER, CTRL, ecodes.KEY_A))
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        self.assertTrue(tracker.rescan())
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True, ctrl=True))
        self.assertTrue(tracker.eligible_for_chord())
        self.assertTrue(tracker.eligible_for_chord(scroll_down=False))
        self.assertFalse(tracker.eligible_for_chord(scroll_down=True))

        tracker.poll_events([10])
        kb._events = [key_event(CTRL, 0)]
        tracker.poll_events([10])
        self.assertFalse(tracker.eligible_for_chord())
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True))

    def test_multi_keyboard_aggregation_does_not_release_early(self) -> None:
        kb1 = FakeKeyboard(10, active=(SUPER,))
        kb2 = FakeKeyboard(11, active=(CTRL, SUPER))
        paths = ["/dev/input/event10", "/dev/input/event11"]
        tracker = make_tracker({paths[0]: kb1, paths[1]: kb2}, paths)
        tracker.rescan()
        self.assertTrue(tracker.eligible_for_chord())

        kb1._events = [key_event(SUPER, 0)]
        tracker.poll_events([10])
        self.assertTrue(tracker.eligible_for_chord())
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True, ctrl=True))

        kb2._events = [key_event(SUPER, 0)]
        tracker.poll_events([11])
        self.assertFalse(tracker.eligible_for_chord())
        self.assertEqual(tracker.modifiers(), Modifiers(ctrl=True))

    def test_removal_unwinds_state_and_cancels_chord(self) -> None:
        kb1 = FakeKeyboard(10, active=(SUPER,))
        kb2 = FakeKeyboard(11, active=(CTRL,))
        paths = ["/dev/input/event10", "/dev/input/event11"]
        tracker = make_tracker({paths[0]: kb1, paths[1]: kb2}, paths)
        tracker.rescan()
        state = ChordState()
        state.process_event(KEY, ecodes.BTN_LEFT, 1, tracker.modifiers())
        self.assertTrue(state.in_chord)

        paths.remove("/dev/input/event10")
        self.assertTrue(tracker.rescan())
        self.assertTrue(kb1.closed)
        self.assertEqual(tracker.modifiers(), Modifiers(ctrl=True))
        self.assertTrue(state.update_modifiers(tracker.modifiers()).chord_up)
        self.assertFalse(state.in_chord)

    def test_syn_dropped_resyncs_from_active_keys(self) -> None:
        kb = FakeKeyboard(
            10,
            active=(SUPER, CTRL),
            events=(InputEvent(0, 0, SYN, ecodes.SYN_DROPPED, 0),),
        )
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        tracker.rescan()
        self.assertTrue(tracker.eligible_for_chord())
        kb._active = {SUPER}
        tracker.poll_events([10])
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True))
        self.assertFalse(tracker.eligible_for_chord())

    def test_syn_dropped_discards_through_next_syn_report(self) -> None:
        kb = FakeKeyboard(10, active=(SUPER, CTRL))
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        tracker.rescan()
        kb._active = {SUPER}
        kb._events = [
            InputEvent(0, 0, SYN, ecodes.SYN_DROPPED, 0),
            key_event(CTRL, 0),  # stale event before SYN_REPORT: must be discarded
            key_event(SUPER, 0),  # stale event before SYN_REPORT: must be discarded
            InputEvent(0, 0, SYN, ecodes.SYN_REPORT, 0),
            key_event(CTRL, 1),  # fresh event after SYN_REPORT
        ]
        tracker.poll_events([10])
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True, ctrl=True))
        # Final resync at SYN_REPORT reads active_keys={SUPER}, so CTRL press
        # after SYN_REPORT is applied on top of that.
        self.assertTrue(tracker.eligible_for_chord())

    def test_syn_dropped_discard_persists_across_batches(self) -> None:
        kb = FakeKeyboard(10, active=(SUPER, CTRL))
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        tracker.rescan()
        kb._active = {SUPER}
        # Batch 1: SYN_DROPPED plus stale events (no SYN_REPORT yet).
        kb._events = [
            InputEvent(0, 0, SYN, ecodes.SYN_DROPPED, 0),
            key_event(SUPER, 0),
        ]
        tracker.poll_events([10])
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True))
        # Batch 2: more stale events still discarded.
        kb._events = [key_event(CTRL, 0)]
        tracker.poll_events([10])
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True))
        # Batch 3: SYN_REPORT ends discard; fresh event is applied.
        kb._events = [
            key_event(CTRL, 0),
            InputEvent(0, 0, SYN, ecodes.SYN_REPORT, 0),
            key_event(CTRL, 1),
        ]
        tracker.poll_events([10])
        self.assertEqual(tracker.modifiers(), Modifiers(super_key=True, ctrl=True))

    def test_blocking_io_error_keeps_keyboard_alive(self) -> None:
        kb = FakeKeyboard(
            10,
            active=(SUPER, CTRL),
            error_on_iteration=BlockingIOError(errno.EAGAIN, "no data"),
        )
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        tracker.rescan()
        before = tracker.generation
        tracker.poll_events([10])
        self.assertFalse(kb.closed)
        self.assertEqual(list(tracker.devices), paths)
        self.assertEqual(tracker.generation, before)
        self.assertTrue(tracker.eligible_for_chord())

    def test_generator_oserror_drops_keyboard_and_bumps_generation(self) -> None:
        kb = FakeKeyboard(
            10,
            active=(SUPER, CTRL),
            error_on_iteration=OSError(errno.EIO, "device disconnected"),
        )
        paths = ["/dev/input/event10"]
        tracker = make_tracker({paths[0]: kb}, paths)
        tracker.rescan()
        before = tracker.generation
        tracker.poll_events([10])  # Must not raise.
        self.assertTrue(kb.closed)
        self.assertEqual(tracker.devices, {})
        self.assertEqual(tracker.modifiers(), Modifiers())
        self.assertEqual(tracker.generation, before + 1)

    def test_close_guards_oserror(self) -> None:
        kb = FakeKeyboard(10)

        def broken_close() -> None:
            raise OSError(errno.EIO, "close failed")

        kb.close = broken_close  # type: ignore[method-assign]
        tracker = make_tracker({"/dev/input/event10": kb}, ["/dev/input/event10"])
        tracker.rescan()
        tracker.close()
        self.assertEqual(tracker.devices, {})

    def test_excludes_own_virtual_devices_by_name_and_phys(self) -> None:
        mirror = FakeKeyboard(10, name=MIRROR_NAME, phys=MIRROR_PHYS, active=(SUPER, CTRL))
        chord = FakeKeyboard(11, name=CHORD_NAME, phys=CHORD_PHYS, active=(SUPER,))
        real = FakeKeyboard(12, active=(CTRL,))
        paths = ["/dev/input/event10", "/dev/input/event11", "/dev/input/event12"]
        tracker = make_tracker({paths[0]: mirror, paths[1]: chord, paths[2]: real}, paths)
        tracker.rescan()
        self.assertEqual(list(tracker.devices), ["/dev/input/event12"])
        self.assertEqual(tracker.modifiers(), Modifiers(ctrl=True))

    def test_inaccessible_keyboards_are_reported_via_sysfs(self) -> None:
        # Real kernel format: unsigned-long words printed highest-word-first.
        # KEY_LEFTMETA=125 is word 1 bit 61 -> "2000000000000000 0".
        cases = {
            "event10": "2000000000000000 0",  # modifier-only keyboard
            "event11": "0 0 0 2000000000000000 0",  # extended bitmap, word 1 bit 61
            "event2": "402000007 ff803078f800d001 feffffdfffcfffff fffffffffffffffe",
            "event4": "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe",
        }
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = os.path.join(tmp, "sysfs")
            for node, caps in cases.items():
                write_sysfs_caps(sysfs, node, caps)

            def deny(_path: str) -> FakeKeyboard:
                raise PermissionError(errno.EACCES, "denied")

            tracker = KeyboardTracker(
                list_paths=lambda _d: [f"/dev/input/{n}" for n in cases],
                open_device=deny,
                sysfs_dir=sysfs,
            )
            tracker.rescan()
            self.assertEqual(tracker.devices, {})
            self.assertEqual(tracker.inaccessible_paths, {f"/dev/input/{n}" for n in cases})

    def test_unreadable_power_button_and_expert_are_ignored(self) -> None:
        # Captured live sysfs samples: event0 power button (KEY_POWER=116,
        # word 1 bit 52), event3 Expert (BTN_LEFT..BTN_EXTRA=272..276, word 4).
        cases = {
            "event0": ("8000 10000000000000 0", "3"),
            "event3": ("1f0000 0 0 0 0", "120013"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = os.path.join(tmp, "sysfs")
            for node, (key_caps, ev_caps) in cases.items():
                write_sysfs_caps(sysfs, node, key_caps, ev_caps)

            def deny(_path: str) -> FakeKeyboard:
                raise PermissionError(errno.EACCES, "denied")

            tracker = KeyboardTracker(
                list_paths=lambda _d: [f"/dev/input/{n}" for n in cases],
                open_device=deny,
                sysfs_dir=sysfs,
            )
            tracker.rescan()
            self.assertEqual(tracker.devices, {})
            self.assertEqual(tracker.inaccessible_paths, set())

    def test_open_keyboard_uses_readonly(self) -> None:
        with mock.patch("evdev_remap.keyboards.evdev.InputDevice") as ctor:
            open_keyboard("/dev/input/event10")
        ctor.assert_called_once_with("/dev/input/event10", readonly=True)

    def test_hotplug_and_close(self) -> None:
        kb = FakeKeyboard(10, active=(SUPER, CTRL))
        paths: list[str] = []
        tracker = make_tracker({"/dev/input/event10": kb}, paths)
        self.assertFalse(tracker.rescan())
        self.assertFalse(tracker.eligible_for_chord())
        paths.append("/dev/input/event10")
        self.assertTrue(tracker.rescan())
        self.assertTrue(tracker.eligible_for_chord())
        tracker.close()
        self.assertTrue(kb.closed)
        self.assertEqual(tracker.devices, {})


if __name__ == "__main__":
    unittest.main()
