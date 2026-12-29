"""Physical Expert discovery, virtual uinput pointers and event writing."""

from __future__ import annotations

import contextlib
import errno
import glob
import logging
import os
import re
import stat
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import evdev
from evdev import ecodes

from .constants import (
    BTN_RIGHT,
    CHORD_BUSTYPE,
    CHORD_NAME,
    CHORD_PHYS,
    CHORD_PRODUCT_ID,
    CHORD_VENDOR_ID,
    CHORD_VERSION,
    DEFAULT_BTN_CODES,
    DEFAULT_REL_CODES,
    EXPERT_NAME,
    EXPERT_PRODUCT_ID,
    EXPERT_VENDOR_ID,
    MIRROR_PHYS,
    PHYS_MARKER_PREFIX,
)
from .state import Event

LOGGER = logging.getLogger(__name__)

POINTER_BTN_CODES: frozenset[int] = frozenset(range(0x110, 0x120))
UINPUT_NODE: str = "/dev/uinput"
SYSFS_INPUT_CLASS: str = "/sys/class/input"
_EVENT_NODE_RE = re.compile(r"event\d+\Z")


class DeviceAccessError(RuntimeError):
    """Raised when required input devices or uinput are not accessible."""


class DeviceNotFoundError(RuntimeError):
    """Raised when the physical Expert trackball cannot be found."""


class PointerDevice(Protocol):
    """Subset of evdev.InputDevice / evdev.UInput used by the daemon."""

    def capabilities(self) -> dict[int, list[int]]: ...
    def active_keys(self) -> list[int]: ...
    def read(self) -> Iterator[evdev.InputEvent]: ...
    def fileno(self) -> int: ...
    def grab(self) -> None: ...
    def ungrab(self) -> None: ...
    def close(self) -> None: ...
    def write_event(self, event: evdev.InputEvent) -> None: ...
    def syn(self) -> None: ...

    name: str
    phys: str
    info: Any


@dataclass
class VirtualDevices:
    """Created uinput pointers plus the physical source."""

    source: PointerDevice
    mirror: Any
    chord: Any


def list_event_paths(device_dir: str = "/dev/input") -> list[str]:
    """List all event* char nodes, including unreadable ones (for classification)."""
    if not os.path.isdir(device_dir):
        return []
    paths: list[str] = []
    for path in glob.glob(os.path.join(device_dir, "event*")):
        try:
            if stat.S_ISCHR(os.stat(path).st_mode):
                paths.append(path)
        except OSError:
            continue  # Device vanished mid-scan.
    return sorted(paths)


def _read_sysfs_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return None


def sysfs_identity(
    path: str, sysfs_dir: str = SYSFS_INPUT_CLASS
) -> tuple[str, int | None, int | None] | None:
    """Read (name, vendor, product) from sysfs without opening the event node."""
    node = os.path.basename(path)
    if not _EVENT_NODE_RE.match(node):
        return None
    base = os.path.join(sysfs_dir, node, "device")
    name = _read_sysfs_text(os.path.join(base, "name")) or ""
    vendor_text = _read_sysfs_text(os.path.join(base, "id/vendor"))
    product_text = _read_sysfs_text(os.path.join(base, "id/product"))
    try:
        vendor = int(vendor_text, 16) if vendor_text else None
        product = int(product_text, 16) if product_text else None
    except ValueError:
        return None
    if not name and vendor is None and product is None:
        return None
    return name, vendor, product


def sysfs_is_expert(path: str, sysfs_dir: str = SYSFS_INPUT_CLASS) -> bool:
    """True when sysfs identifies the node as the physical Expert (VID/PID)."""
    identity = sysfs_identity(path, sysfs_dir)
    return (
        identity is not None
        and identity[1] == EXPERT_VENDOR_ID
        and identity[2] == EXPERT_PRODUCT_ID
    )


def is_expert_device(device: PointerDevice) -> bool:
    """Match the physical Expert by VID/PID/name and exclude virtual markers."""
    phys = getattr(device, "phys", "")
    info = getattr(device, "info", None)
    return (
        device.name == EXPERT_NAME
        and info is not None
        and info.vendor == EXPERT_VENDOR_ID
        and info.product == EXPERT_PRODUCT_ID
        and not phys.startswith(PHYS_MARKER_PREFIX)
    )


def _expert_access_error(path: str, exc: OSError) -> DeviceAccessError:
    return DeviceAccessError(
        f"physical Expert at {path} is not accessible ({exc}); grant input access before starting"
    )


def find_physical_expert(
    *,
    source_path: str | None = None,
    device_dir: str = "/dev/input",
    open_device: Callable[[str], PointerDevice] | None = None,
    list_paths: Callable[[str], list[str]] = list_event_paths,
    sysfs_dir: str = SYSFS_INPUT_CLASS,
) -> PointerDevice:
    """Find the physical Expert read-only, or open an explicit source path override."""
    opener = open_device or (lambda path: evdev.InputDevice(path, readonly=True))
    paths = [source_path] if source_path else sorted(list_paths(device_dir))
    for path in paths:
        try:
            device = opener(path)
        except OSError as exc:
            if source_path:
                raise DeviceAccessError(f"cannot open source {path}: {exc}") from exc
            if exc.errno == errno.ENOENT:
                continue  # Device disappeared mid-scan.
            if sysfs_is_expert(path, sysfs_dir):
                raise _expert_access_error(path, exc) from exc
            LOGGER.debug("skipping unreadable non-Expert device %s: %s", path, exc)
            continue
        if is_expert_device(device):
            LOGGER.info("physical Expert found at %s", path)
            return device
        with contextlib.suppress(OSError):
            device.close()
        if source_path:
            raise DeviceNotFoundError(f"{path} is not a Kensington Expert Mouse")
    raise DeviceNotFoundError(
        "Kensington Expert Mouse (047d:1020, 'Kensington Expert Mouse') not found"
    )


def mirror_event_spec(source: PointerDevice) -> dict[int, list[int]]:
    """Pointer capabilities copied from the physical Expert (filtered).

    Only pointer button (EV_KEY) and relative motion/scroll (EV_REL) codes are
    advertised: SYN is synthesized by UInput.syn(), and EV_FF/LED/etc. are
    intentionally omitted to avoid firmware side effects and unwanted
    force-feedback channels on the virtual mirror.
    """
    caps = source.capabilities()
    keys = set(caps.get(ecodes.EV_KEY, [])) & POINTER_BTN_CODES
    keys.update(DEFAULT_BTN_CODES)
    rel = set(caps.get(ecodes.EV_REL, [])) & set(ecodes.REL)
    rel.update(DEFAULT_REL_CODES)
    return {
        ecodes.EV_KEY: sorted(keys),
        ecodes.EV_REL: sorted(rel),
    }


def chord_event_spec() -> dict[int, list[int]]:
    """Minimal pointer capabilities for the synthetic BTN_RIGHT chord helper."""
    return {
        ecodes.EV_KEY: [BTN_RIGHT],
        ecodes.EV_REL: sorted({ecodes.REL_X, ecodes.REL_Y}),
    }


def mirror_kwargs(source: PointerDevice) -> dict[str, Any]:
    """UInput constructor args copying physical identity plus a unique phys."""
    info = source.info
    return {
        "events": mirror_event_spec(source),
        "name": source.name,
        "vendor": info.vendor,
        "product": info.product,
        "version": info.version,
        "bustype": info.bustype,
        "phys": MIRROR_PHYS,
        "input_props": [],
    }


def chord_kwargs() -> dict[str, Any]:
    """UInput constructor args for the distinct chord helper device."""
    return {
        "events": chord_event_spec(),
        "name": CHORD_NAME,
        "vendor": CHORD_VENDOR_ID,
        "product": CHORD_PRODUCT_ID,
        "version": CHORD_VERSION,
        "bustype": CHORD_BUSTYPE,
        "phys": CHORD_PHYS,
        "input_props": [],
    }


def check_uinput_access(devnode: str = UINPUT_NODE) -> None:
    """Fail early before grabbing if /dev/uinput is not a writable char device."""
    try:
        mode = os.stat(devnode).st_mode
    except OSError as exc:
        raise DeviceAccessError(f"{devnode} is not available: {exc}") from exc
    if not stat.S_ISCHR(mode):
        raise DeviceAccessError(f"{devnode} is not a character device")
    try:
        fd = os.open(devnode, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as exc:
        raise DeviceAccessError(
            f"{devnode} is not writable; grant uinput access before starting"
        ) from exc
    os.close(fd)


def create_virtual_devices(
    source: PointerDevice,
    *,
    uinput_factory: Callable[..., Any] = evdev.UInput,
    settle_delay: float = 0.15,
) -> VirtualDevices:
    """Create mirror and chord uinput pointers; settle before the caller grabs."""
    try:
        mirror = uinput_factory(**mirror_kwargs(source))
    except OSError as exc:
        raise DeviceAccessError(f"cannot create mirror uinput device: {exc}") from exc
    try:
        chord = uinput_factory(**chord_kwargs())
    except OSError as exc:
        with contextlib.suppress(OSError):
            mirror.close()
        raise DeviceAccessError(f"cannot create chord uinput device: {exc}") from exc
    if settle_delay > 0:
        time.sleep(settle_delay)
    LOGGER.info("virtual pointer devices created")
    return VirtualDevices(source=source, mirror=mirror, chord=chord)


def grab_source(source: PointerDevice) -> None:
    """Exclusively grab the physical device (EVIOCGRAB)."""
    try:
        source.grab()
    except OSError as exc:
        raise DeviceAccessError(f"cannot grab physical Expert: {exc}") from exc
    LOGGER.info("physical Expert grabbed")


def release_source(source: PointerDevice) -> None:
    """Release the physical device grab if held."""
    try:
        source.ungrab()
    except OSError as exc:
        LOGGER.warning("ungrab failed: %s", exc)


def source_held_buttons(source: PointerDevice) -> set[int]:
    """Return physical buttons already held before the grab (best effort)."""
    try:
        return held_buttons_from_codes(source.active_keys())
    except OSError:
        return set()


def write_events(device: Any, events: Sequence[Event]) -> None:
    """Write pointer events with one trailing SYN_REPORT frame."""
    if not events:
        return
    now = time.time()
    sec = int(now)
    usec = int((now - sec) * 1_000_000)
    for ev_type, code, value in events:
        device.write_event(evdev.InputEvent(sec, usec, ev_type, code, value))
    device.syn()


def write_button(device: Any, code: int, value: int) -> None:
    """Write a single pointer button event with SYN_REPORT."""
    write_events(device, [(ecodes.EV_KEY, code, value)])


def close_virtual_devices(virtuals: VirtualDevices) -> None:
    """Close both uinput pointers."""
    for name, device in (("mirror", virtuals.mirror), ("chord", virtuals.chord)):
        try:
            device.close()
        except OSError as exc:
            LOGGER.warning("cannot close %s uinput device: %s", name, exc)


def held_buttons_from_codes(codes: Iterable[int]) -> set[int]:
    """Filter active key codes down to pointer button codes."""
    return set(codes) & POINTER_BTN_CODES
