"""Read-only keyboard discovery and modifier tracking (never grabs devices)."""

from __future__ import annotations

import contextlib
import ctypes
import logging
import os
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Protocol

import evdev
from evdev import ecodes

from .constants import (
    ALT_KEYS,
    CHORD_PHYS,
    CTRL_KEYS,
    MIRROR_PHYS,
    MODIFIER_KEYS,
    PHYS_MARKER_PREFIX,
    SHIFT_KEYS,
    SUPER_KEYS,
    VIRTUAL_NAMES,
)
from .devices import SYSFS_INPUT_CLASS, list_event_paths, sysfs_identity
from .state import Modifiers

LOGGER = logging.getLogger(__name__)
SYSFS_WORD_BITS: int = ctypes.sizeof(ctypes.c_ulong) * 8


class KeyboardDevice(Protocol):
    """Minimal read-only interface implemented by evdev.InputDevice."""

    name: str
    phys: str

    def capabilities(self) -> dict[int, list[int]]: ...
    def active_keys(self) -> list[int]: ...
    def read(self) -> Iterator[evdev.InputEvent]: ...
    def fileno(self) -> int: ...
    def close(self) -> None: ...


def open_keyboard(path: str) -> KeyboardDevice:
    """Open /dev/input/event* read-only so keyboard input is never consumed."""
    return evdev.InputDevice(path, readonly=True)


def sysfs_has_modifier_keys(path: str, sysfs_dir: str = SYSFS_INPUT_CLASS) -> bool:
    """Check sysfs EV_KEY capability bitmask for modifiers without opening the node.

    Kernel ``capabilities/key`` prints unsigned-long words highest-word-first
    (e.g. on x86_64: ``"2000000000000000 0"`` for KEY_LEFTMETA=125, word 1
    bit 61). Reverse the tokens so word 0 is first, then index by
    ``code // SYSFS_WORD_BITS``.
    """
    node = os.path.basename(path)
    base = os.path.join(sysfs_dir, node, "device", "capabilities")
    try:
        with open(os.path.join(base, "ev"), encoding="utf-8") as handle:
            ev_bits = int(handle.read().strip(), 16)
        if not ev_bits & (1 << ecodes.EV_KEY):
            return False
        with open(os.path.join(base, "key"), encoding="utf-8") as handle:
            words = [int(token, 16) for token in reversed(handle.read().split())]
    except (OSError, ValueError):
        return False
    for code in MODIFIER_KEYS:
        word_index, bit = divmod(code, SYSFS_WORD_BITS)
        if word_index < len(words) and words[word_index] & (1 << bit):
            return True
    return False


@dataclass
class _TrackedKeyboard:
    device: KeyboardDevice
    pressed: set[int] = field(default_factory=set)


class KeyboardTracker:
    """Aggregate modifier state across physical keyboards without grabbing."""

    def __init__(
        self,
        *,
        device_dir: str = "/dev/input",
        open_device: Callable[[str], KeyboardDevice] = open_keyboard,
        list_paths: Callable[[str], list[str]] = list_event_paths,
        rescan_interval: float = 1.0,
        excluded_names: frozenset[str] = frozenset(),
        excluded_phys: frozenset[str] = frozenset(),
        phys_prefixes: tuple[str, ...] = (PHYS_MARKER_PREFIX,),
        sysfs_dir: str = SYSFS_INPUT_CLASS,
    ) -> None:
        self.device_dir = device_dir
        self._open_device = open_device
        self._list_paths = list_paths
        self.rescan_interval = rescan_interval
        self._excluded_names = excluded_names | VIRTUAL_NAMES
        self._excluded_phys = excluded_phys | frozenset({MIRROR_PHYS, CHORD_PHYS})
        self._phys_prefixes = phys_prefixes
        self._sysfs_dir = sysfs_dir
        self._devices: dict[str, _TrackedKeyboard] = {}
        self._ignored: set[str] = set()
        self._inaccessible: set[str] = set()
        self._failed: set[str] = set()
        self._discard_until_report: set[str] = set()
        self._generation: int = 0

    @property
    def devices(self) -> dict[str, KeyboardDevice]:
        """Currently tracked keyboard devices by path."""
        return {path: item.device for path, item in self._devices.items()}

    @property
    def inaccessible_paths(self) -> set[str]:
        """System keyboard candidates that could not be opened (permission denied)."""
        return set(self._inaccessible)

    @property
    def generation(self) -> int:
        """Increments whenever the tracked device set changes."""
        return self._generation

    def _is_own_virtual(self, device: KeyboardDevice) -> bool:
        name = getattr(device, "name", "")
        phys = getattr(device, "phys", "")
        if name in self._excluded_names or phys in self._excluded_phys:
            return True
        return any(phys.startswith(prefix) for prefix in self._phys_prefixes)

    def _is_keyboard(self, device: KeyboardDevice) -> bool:
        if self._is_own_virtual(device):
            return False
        key_codes = device.capabilities().get(ecodes.EV_KEY, [])
        return bool(MODIFIER_KEYS.intersection(key_codes))

    def _sysfs_keyboard_unreadable(self, path: str) -> bool:
        """Distinguish an unreadable keyboard from an unreachable power button etc."""
        identity = sysfs_identity(path, self._sysfs_dir)
        if identity is not None and identity[0] in self._excluded_names:
            return False
        return sysfs_has_modifier_keys(path, self._sysfs_dir)

    def _active_modifiers(self, device: KeyboardDevice) -> set[int]:
        try:
            return set(MODIFIER_KEYS.intersection(device.active_keys()))
        except OSError:
            LOGGER.warning("keyboard state resync failed; assuming no modifiers")
            return set()

    def rescan(self) -> bool:
        """Discover hotplugged keyboards and drop removed ones; return True on change."""
        self._failed.clear()
        paths = set(self._list_paths(self.device_dir))
        changed = False

        for path in list(self._devices):
            if path not in paths:
                self._drop_device(path, reason="keyboard removed")
                changed = True

        self._ignored.intersection_update(paths)
        self._inaccessible.intersection_update(paths)

        for path in sorted(paths - set(self._devices) - self._ignored - self._failed):
            try:
                device = self._open_device(path)
            except OSError as exc:
                if self._sysfs_keyboard_unreadable(path):
                    self._inaccessible.add(path)
                    self._ignored.discard(path)
                    LOGGER.warning("keyboard %s is not readable: %s", path, exc)
                else:
                    self._ignored.add(path)
                    self._inaccessible.discard(path)
                    LOGGER.debug("skipping unreadable non-keyboard device %s: %s", path, exc)
                continue
            self._inaccessible.discard(path)
            if not self._is_keyboard(device):
                self._ignored.add(path)
                with contextlib.suppress(OSError):
                    device.close()
                continue
            pressed = self._active_modifiers(device)
            self._devices[path] = _TrackedKeyboard(device=device, pressed=pressed)
            self._generation += 1
            LOGGER.info("keyboard added")
            changed = True
        return changed

    def fds(self) -> list[int]:
        """File descriptors to watch for keyboard events."""
        return [item.device.fileno() for item in self._devices.values()]

    def device_for_fd(self, fd: int) -> KeyboardDevice | None:
        for item in self._devices.values():
            if item.device.fileno() == fd:
                return item.device
        return None

    def poll_events(self, fds: Iterable[int]) -> None:
        """Read already-ready keyboard fds and update per-device pressed sets."""
        ready = set(fds)
        for path, item in list(self._devices.items()):
            if item.device.fileno() not in ready:
                continue
            try:
                # evdev.InputDevice.read() is a generator; errors surface on iteration.
                for event in item.device.read():
                    if event.type == ecodes.EV_SYN:
                        if event.code == ecodes.SYN_DROPPED:
                            self.resync_device(path)
                            self._discard_until_report.add(path)
                        elif event.code == ecodes.SYN_REPORT and path in self._discard_until_report:
                            self.resync_device(path)
                            self._discard_until_report.discard(path)
                        continue
                    if path in self._discard_until_report:
                        continue  # Discard stale events across batches until SYN_REPORT.
                    if event.type == ecodes.EV_KEY and event.code in MODIFIER_KEYS:
                        if event.value == 0:
                            item.pressed.discard(event.code)
                        else:
                            item.pressed.add(event.code)
            except BlockingIOError:
                self._failed.discard(path)
                continue  # No more events ready; keyboard is still alive.
            except OSError as exc:
                LOGGER.warning("keyboard %s disconnected: %s", path, exc)
                self._drop_device(path, reason="keyboard removed")
                continue
            self._failed.discard(path)

    def resync_device(self, path: str) -> None:
        """Rebuild one keyboard's modifier state after SYN_DROPPED."""
        item = self._devices.get(path)
        if item is None:
            return
        item.pressed = self._active_modifiers(item.device)

    def resync_all(self) -> None:
        for path in list(self._devices):
            self.resync_device(path)

    def _drop_device(self, path: str, reason: str = "keyboard removed") -> None:
        item = self._devices.pop(path, None)
        if item is None:
            return
        with contextlib.suppress(OSError):
            item.device.close()
        self._failed.add(path)
        self._discard_until_report.discard(path)
        self._generation += 1
        LOGGER.info(reason)

    def modifiers(self) -> Modifiers:
        """Aggregate modifiers across keyboards (each keyboard tracked separately)."""
        pressed: set[int] = set()
        for item in self._devices.values():
            pressed.update(item.pressed)
        return Modifiers(
            super_key=bool(pressed & SUPER_KEYS),
            shift=bool(pressed & SHIFT_KEYS),
            ctrl=bool(pressed & CTRL_KEYS),
            alt=bool(pressed & ALT_KEYS),
        )

    def eligible_for_chord(self, scroll_down: bool = False) -> bool:
        """Exact chord eligibility helper for the current modifier state."""
        return self.modifiers().chord_eligible(scroll_down=scroll_down)

    def close(self) -> None:
        for path in list(self._devices):
            self._drop_device(path)
        self._failed.clear()
        self._discard_until_report.clear()
