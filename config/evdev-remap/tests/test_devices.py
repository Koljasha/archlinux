"""Device discovery, uinput constructor args and action-to-uinput mapping."""

from __future__ import annotations

import errno
import os
import stat
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evdev import InputEvent, ecodes

from evdev_remap import daemon as daemon_module
from evdev_remap import devices
from evdev_remap.constants import (
    BTN_LEFT,
    BTN_MIDDLE,
    BTN_RIGHT,
    CHORD_NAME,
    CHORD_PHYS,
    CHORD_VENDOR_ID,
    DEFAULT_BTN_CODES,
    DEFAULT_REL_CODES,
    EXPERT_NAME,
    EXPERT_PRODUCT_ID,
    EXPERT_VENDOR_ID,
    MIRROR_PHYS,
)
from evdev_remap.keyboards import KeyboardTracker

KEY = ecodes.EV_KEY
REL = ecodes.EV_REL
SYN = ecodes.EV_SYN


def ev(ev_type: int, code: int, value: int) -> InputEvent:
    return InputEvent(0, 0, ev_type, code, value)


class FakeSource:
    def __init__(
        self,
        log: list[str],
        *,
        phys: str = "usb-0000:00:14.0/input0",
        active: tuple[int, ...] = (),
        events: tuple[InputEvent, ...] = (),
    ) -> None:
        self.name = EXPERT_NAME
        self.phys = phys
        self.info = SimpleNamespace(
            vendor=EXPERT_VENDOR_ID,
            product=EXPERT_PRODUCT_ID,
            version=0x0110,
            bustype=ecodes.BUS_USB,
        )
        self.log = log
        self._active = set(active)
        self._events = list(events)
        self.grabbed = False
        self.closed = False
        self.read_calls = 0

    def capabilities(self) -> dict[int, list[int]]:
        return {
            KEY: sorted(DEFAULT_BTN_CODES),
            REL: [
                ecodes.REL_X,
                ecodes.REL_Y,
                ecodes.REL_WHEEL,
                ecodes.REL_WHEEL_HI_RES,
                ecodes.REL_HWHEEL,
                ecodes.REL_HWHEEL_HI_RES,
            ],
            SYN: [ecodes.SYN_REPORT],
            ecodes.EV_FF: [ecodes.FF_RUMBLE],
        }

    def active_keys(self) -> list[int]:
        return list(self._active)

    def read(self):
        """Generator matching evdev.InputDevice.read(); BlockingIOError when drained."""
        self.read_calls += 1
        self.log.append("read")
        if not self._events:
            raise BlockingIOError(errno.EAGAIN, "no events")
        events = self._events
        self._events = []
        yield from events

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


class FakeUInput:
    def __init__(self, log: list[str], calls: list[dict], **kwargs) -> None:
        self.name = kwargs["name"]
        self.phys = kwargs["phys"]
        self.kwargs = kwargs
        self.written: list[InputEvent] = []
        self.syn_count = 0
        self.closed = False
        calls.append(kwargs)
        log.append(f"create:{kwargs['phys']}")

    def write_event(self, event: InputEvent) -> None:
        self.written.append(event)

    def syn(self) -> None:
        self.syn_count += 1

    def close(self) -> None:
        self.closed = True


class FakeKeyboard:
    def __init__(self, fd: int, active: tuple[int, ...] = ()) -> None:
        self.fd = fd
        self.name = "USB Keyboard"
        self.phys = "usb-0000:00:14.0/input1"
        self._active = set(active)
        self.events: list[InputEvent] = []

    def capabilities(self) -> dict[int, list[int]]:
        return {KEY: [ecodes.KEY_LEFTMETA, ecodes.KEY_LEFTCTRL]}

    def active_keys(self) -> list[int]:
        return list(self._active)

    def read(self):
        events = self.events
        self.events = []
        yield from events

    def fileno(self) -> int:
        return self.fd

    def close(self) -> None:
        pass


def write_sysfs_expert(sysfs_dir: str, node: str) -> None:
    device = os.path.join(sysfs_dir, node, "device")
    os.makedirs(os.path.join(device, "id"), exist_ok=True)
    with open(os.path.join(device, "name"), "w", encoding="utf-8") as handle:
        handle.write(EXPERT_NAME + "\n")
    with open(os.path.join(device, "id/vendor"), "w", encoding="utf-8") as handle:
        handle.write("047d\n")
    with open(os.path.join(device, "id/product"), "w", encoding="utf-8") as handle:
        handle.write("1020\n")


class DevicesTests(unittest.TestCase):
    def test_capabilities_and_constructor_args(self) -> None:
        log: list[str] = []
        source = FakeSource(log)
        mirror = devices.mirror_kwargs(source)
        chord = devices.chord_kwargs()

        self.assertEqual(mirror["name"], EXPERT_NAME)
        self.assertEqual(mirror["vendor"], EXPERT_VENDOR_ID)
        self.assertEqual(mirror["product"], EXPERT_PRODUCT_ID)
        self.assertEqual(mirror["version"], source.info.version)
        self.assertEqual(mirror["bustype"], ecodes.BUS_USB)
        self.assertEqual(mirror["phys"], MIRROR_PHYS)
        self.assertEqual(mirror["events"][KEY], sorted(DEFAULT_BTN_CODES))
        self.assertTrue(DEFAULT_REL_CODES.issubset(mirror["events"][REL]))
        self.assertNotIn(SYN, mirror["events"])
        self.assertNotIn(ecodes.EV_FF, mirror["events"])

        self.assertNotEqual(chord["name"], EXPERT_NAME)
        self.assertEqual(chord["name"], CHORD_NAME)
        self.assertNotEqual(chord["vendor"], EXPERT_VENDOR_ID)
        self.assertEqual(chord["vendor"], CHORD_VENDOR_ID)
        self.assertEqual(chord["phys"], CHORD_PHYS)
        self.assertEqual(chord["events"][KEY], [BTN_RIGHT])
        self.assertEqual(chord["events"][REL], [ecodes.REL_X, ecodes.REL_Y])

    def test_discovery_matches_expert_and_skips_virtuals(self) -> None:
        log: list[str] = []
        fake = FakeSource(log)
        virtual = FakeSource(log, phys=MIRROR_PHYS)
        other = FakeSource(log)
        other.name = "Some Mouse"
        mapping = {
            "/dev/input/event0": virtual,
            "/dev/input/event1": other,
            "/dev/input/event2": fake,
        }
        found = devices.find_physical_expert(
            device_dir="/dev/input",
            list_paths=lambda _d: list(mapping),
            open_device=lambda path: mapping[path],
        )
        self.assertIs(found, fake)
        with self.assertRaises(devices.DeviceNotFoundError):
            devices.find_physical_expert(
                source_path="/dev/input/event0",
                open_device=lambda path: mapping[path],
            )

    def test_expert_eacces_via_sysfs_is_access_error_not_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = os.path.join(tmp, "sysfs")
            write_sysfs_expert(sysfs, "event3")

            def deny(path: str) -> FakeSource:
                raise PermissionError(errno.EACCES, "permission denied")

            with self.assertRaises(devices.DeviceAccessError) as ctx:
                devices.find_physical_expert(
                    list_paths=lambda _d: ["/dev/input/event0", "/dev/input/event3"],
                    open_device=deny,
                    sysfs_dir=sysfs,
                )
            self.assertIn("event3", str(ctx.exception))
            self.assertIn("grant input access", str(ctx.exception))

    def test_unreadable_non_expert_devices_are_not_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sysfs = os.path.join(tmp, "sysfs")
            write_sysfs_expert(sysfs, "event3")

            def opener(path: str):
                if path == "/dev/input/event3":
                    return FakeSource([])
                raise PermissionError(errno.EACCES, "power button denied")

            found = devices.find_physical_expert(
                list_paths=lambda _d: ["/dev/input/event0", "/dev/input/event3"],
                open_device=opener,
                sysfs_dir=sysfs,
            )
            self.assertEqual(found.name, EXPERT_NAME)

    def test_list_event_paths_includes_unreadable_char_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            readable = os.path.join(tmp, "event0")
            unreadable = os.path.join(tmp, "event1")
            os.mkfifo(readable)
            os.chmod(readable, 0o000)
            with open(unreadable, "wb"):
                pass  # Regular file: not a char device.
            # Only inject real char devices via a fake stat to avoid touching hardware.
            real_stat = os.stat
            with mock.patch.object(
                devices.os,
                "stat",
                side_effect=lambda p: (
                    SimpleNamespace(st_mode=stat.S_IFCHR | 0o000) if p == readable else real_stat(p)
                ),
            ):
                self.assertEqual(devices.list_event_paths(tmp), [readable])
            os.chmod(readable, 0o600)

    def test_create_virtual_devices_closes_mirror_on_chord_failure(self) -> None:
        source = FakeSource([])
        mirror = FakeUInput([], [], name="m", phys=MIRROR_PHYS)
        with (
            mock.patch.object(
                devices,
                "mirror_kwargs",
                return_value={"name": "m", "phys": MIRROR_PHYS},
            ),
            mock.patch.object(
                devices,
                "chord_kwargs",
                return_value={"name": "c", "phys": CHORD_PHYS},
            ),
            self.assertRaises(devices.DeviceAccessError) as ctx,
        ):
            devices.create_virtual_devices(
                source,
                uinput_factory=lambda **kw: (
                    mirror
                    if kw["phys"] == MIRROR_PHYS
                    else (_ for _ in ()).throw(OSError("no uinput"))
                ),
                settle_delay=0.0,
            )
        self.assertTrue(mirror.closed)
        self.assertIn("chord uinput", str(ctx.exception))

    def test_check_uinput_access_rejects_non_char_and_unwritable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            node = os.path.join(tmp, "uinput")
            with open(node, "wb"):
                pass
            with self.assertRaises(devices.DeviceAccessError):
                devices.check_uinput_access(node)
            os.chmod(node, 0o000)
            with (
                mock.patch.object(
                    devices.os, "stat", return_value=SimpleNamespace(st_mode=stat.S_IFCHR | 0o600)
                ),
                self.assertRaises(devices.DeviceAccessError),
            ):
                devices.check_uinput_access(node)


class DaemonMappingTests(unittest.TestCase):
    def _make_daemon(
        self,
        *,
        source_active: tuple[int, ...] = (),
        source_events: tuple[InputEvent, ...] = (),
        kb_active: tuple[int, ...] = (ecodes.KEY_LEFTMETA, ecodes.KEY_LEFTCTRL),
    ) -> tuple[daemon_module.Daemon, FakeSource, FakeUInput, FakeUInput, list[str]]:
        log: list[str] = []
        calls: list[dict] = []
        source = FakeSource(log, active=source_active, events=source_events)
        uinputs: list[FakeUInput] = []

        def factory(**kwargs) -> FakeUInput:
            ui = FakeUInput(log, calls, **kwargs)
            uinputs.append(ui)
            return ui

        kb = FakeKeyboard(50, active=kb_active)
        tracker = KeyboardTracker(
            list_paths=lambda _d: ["/dev/input/event50"],
            open_device=lambda _p: kb,
        )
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
        return daemon, source, uinputs[0], uinputs[1], log

    def test_setup_creates_uinputs_before_grab(self) -> None:
        _daemon, source, _mirror, _chord, log = self._make_daemon()
        self.assertEqual(
            log[:3],
            [
                "create:evdev-remap:mirror",
                "create:evdev-remap:chord",
                "grab",
            ],
        )
        self.assertEqual(log[3], "read")  # drain after grab
        self.assertTrue(source.grabbed)

    def test_setup_drains_pre_grab_events_and_seeds_held_buttons(self) -> None:
        daemon, source, mirror, chord, log = self._make_daemon(
            source_active=(BTN_MIDDLE,),
            source_events=(ev(REL, ecodes.REL_X, 11), ev(KEY, BTN_LEFT, 1)),
        )
        self.assertEqual(
            log[:4],
            [
                "create:evdev-remap:mirror",
                "create:evdev-remap:chord",
                "grab",
                "read",
            ],
        )
        self.assertEqual(source.read_calls, 2)  # Events then BlockingIOError.
        self.assertEqual(mirror.written, [])
        self.assertEqual(chord.written, [])
        self.assertEqual(daemon.state._buttons_down, {BTN_MIDDLE})
        self.assertEqual(daemon.state._mirrored_down, {BTN_MIDDLE})

    def test_action_mapping_to_mirror_and_chord(self) -> None:
        daemon, source, mirror, chord, _log = self._make_daemon()
        source.log.clear()
        mirror.written.clear()
        mirror.syn_count = 0
        chord.written.clear()
        chord.syn_count = 0
        daemon.handle_physical_events(
            [
                ev(SYN, ecodes.SYN_REPORT, 0),  # empty frame: no writes
                ev(REL, ecodes.REL_X, 4),
                ev(KEY, BTN_LEFT, 1),  # eligible chord start
                ev(REL, ecodes.REL_WHEEL, 1),  # suppressed
                ev(KEY, BTN_MIDDLE, 1),  # suppressed
                ev(SYN, ecodes.SYN_REPORT, 0),
                ev(REL, ecodes.REL_Y, -2),  # motion during chord
                ev(KEY, BTN_MIDDLE, 0),  # swallowed
                ev(KEY, BTN_LEFT, 0),  # chord end
                ev(SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        # Super released on the keyboard: subsequent LMB is a normal drag.
        kb = next(iter(daemon.tracker.devices.values()))
        assert isinstance(kb, FakeKeyboard)
        kb.events = [InputEvent(0, 0, KEY, ecodes.KEY_LEFTMETA, 0)]
        daemon.tracker.poll_events([kb.fileno()])
        daemon.handle_physical_events(
            [
                ev(REL, ecodes.REL_WHEEL, -1),
                ev(KEY, BTN_LEFT, 1),  # normal drag
                ev(KEY, BTN_LEFT, 0),
                ev(KEY, BTN_RIGHT, 1),  # normal scroll button
                ev(SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        mirror_values = [(e.type, e.code, e.value) for e in mirror.written]
        self.assertEqual(
            mirror_values,
            [
                (REL, ecodes.REL_X, 4),
                (REL, ecodes.REL_Y, -2),
                (REL, ecodes.REL_WHEEL, -1),
                (KEY, BTN_LEFT, 1),
                (KEY, BTN_LEFT, 0),
                (KEY, BTN_RIGHT, 1),
            ],
        )
        self.assertEqual(mirror.syn_count, 3)
        chord_values = [(e.type, e.code, e.value) for e in chord.written]
        self.assertEqual(
            chord_values,
            [
                (KEY, BTN_RIGHT, 1),
                (KEY, BTN_RIGHT, 0),
            ],
        )
        self.assertEqual(chord.syn_count, 2)

    def test_held_scroll_button_before_start_blocks_chord(self) -> None:
        daemon, _source, mirror, chord, _log = self._make_daemon(source_active=(BTN_RIGHT,))
        mirror.written.clear()
        chord.written.clear()
        daemon.handle_physical_events(
            [
                ev(KEY, BTN_LEFT, 1),
                ev(SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        self.assertEqual([(e.type, e.code, e.value) for e in mirror.written], [(KEY, BTN_LEFT, 1)])
        self.assertEqual(chord.written, [])

    def test_shutdown_emits_chord_up_and_ungrabs(self) -> None:
        daemon, source, mirror, chord, log = self._make_daemon()
        daemon.handle_physical_events(
            [
                ev(KEY, BTN_LEFT, 1),
                ev(SYN, ecodes.SYN_REPORT, 0),
            ]
        )
        chord.written.clear()
        daemon.shutdown()
        self.assertEqual([(e.type, e.code, e.value) for e in chord.written], [(KEY, BTN_RIGHT, 0)])
        self.assertIn("ungrab", log)
        self.assertTrue(source.closed)
        self.assertTrue(mirror.closed)
        self.assertTrue(chord.closed)

    def test_shutdown_does_not_ungrab_if_never_grabbed(self) -> None:
        daemon, source, _mirror, _chord, log = self._make_daemon()
        daemon._grabbed = False
        daemon.shutdown()
        self.assertNotIn("ungrab", log)
        self.assertTrue(source.closed)


class InstanceLockTests(unittest.TestCase):
    def test_single_instance_and_no_unlink_on_unlock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "evdev-remap.lock")
            with daemon_module.instance_lock(tmp):
                self.assertTrue(os.path.exists(path))
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                with self.assertRaises(devices.DeviceAccessError), daemon_module.instance_lock(tmp):
                    pass
                self.assertTrue(os.path.exists(path))
            # Lock file remains to avoid unlock/unlink TOCTOU.
            self.assertTrue(os.path.exists(path))
            with daemon_module.instance_lock(tmp):
                pass

    def test_requires_xdg_runtime_dir(self) -> None:
        with (
            mock.patch.dict(os.environ, {}, clear=True),
            self.assertRaises(devices.DeviceAccessError) as ctx,
            daemon_module.instance_lock(),
        ):
            pass
        self.assertIn("XDG_RUNTIME_DIR", str(ctx.exception))

    def test_rejects_non_directory_runtime_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "not-a-dir")
            with open(path, "wb"):
                pass
            with self.assertRaises(devices.DeviceAccessError), daemon_module.instance_lock(path):
                pass

    def test_rejects_symlink_and_non_regular_lock_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "target")
            with open(target, "wb"):
                pass
            os.symlink(target, os.path.join(tmp, "evdev-remap.lock"))
            with self.assertRaises(devices.DeviceAccessError), daemon_module.instance_lock(tmp):
                pass

            os.unlink(os.path.join(tmp, "evdev-remap.lock"))
            os.mkfifo(os.path.join(tmp, "evdev-remap.lock"))
            with self.assertRaises(devices.DeviceAccessError), daemon_module.instance_lock(tmp):
                pass


if __name__ == "__main__":
    unittest.main()
