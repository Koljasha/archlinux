"""Single-threaded evdev remap daemon wiring devices, keyboards and chord state."""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import logging
import os
import selectors
import signal
import stat
import sys
import time
from collections.abc import Callable, Generator, Iterable, Sequence
from typing import Any

from evdev import InputEvent, UInput, ecodes

from . import devices
from .constants import BTN_RIGHT, LOCK_NAME
from .devices import (
    DeviceAccessError,
    VirtualDevices,
    check_uinput_access,
    close_virtual_devices,
    create_virtual_devices,
    find_physical_expert,
    grab_source,
    release_source,
    source_held_buttons,
    write_button,
    write_events,
)
from .keyboards import KeyboardTracker
from .state import ChordActions, ChordState, Event

LOGGER = logging.getLogger(__name__)
MAX_LOOP_TIMEOUT: float = 0.2
DRAIN_LIMIT: int = 1024


@contextlib.contextmanager
def instance_lock(runtime_dir: str | None = None) -> Generator[None, None, None]:
    """Single-instance advisory flock inside a valid private $XDG_RUNTIME_DIR."""
    base = runtime_dir if runtime_dir is not None else os.environ.get("XDG_RUNTIME_DIR")
    if not base:
        raise DeviceAccessError("XDG_RUNTIME_DIR is not set; cannot create instance lock")
    try:
        st_dir = os.stat(base)
    except OSError as exc:
        raise DeviceAccessError(f"XDG_RUNTIME_DIR {base} is not available: {exc}") from exc
    if not stat.S_ISDIR(st_dir.st_mode) or st_dir.st_uid != os.getuid():
        raise DeviceAccessError(
            f"XDG_RUNTIME_DIR {base} must be a directory owned by the current user"
        )
    path = os.path.join(base, LOCK_NAME)
    try:
        fd = os.open(
            path,
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
    except OSError as exc:
        raise DeviceAccessError(f"cannot create instance lock {path}: {exc}") from exc
    try:
        try:
            st = os.fstat(fd)
        except OSError as exc:
            raise DeviceAccessError(f"cannot inspect instance lock {path}: {exc}") from exc
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
            raise DeviceAccessError(
                f"instance lock {path} is not a regular file owned by the current user"
            )
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise DeviceAccessError(f"another evdev-remap instance holds {path}") from exc
        except OSError as exc:
            raise DeviceAccessError(f"cannot lock {path}: {exc}") from exc
        yield
        # Lock file is intentionally left in place: unlinking on unlock races
        # with another instance creating/opening the same path.
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


class Daemon:
    """Coordinate the grabbed Expert, virtual pointers and keyboard trackers."""

    def __init__(
        self,
        *,
        source_path: str | None = None,
        tracker: KeyboardTracker | None = None,
        uinput_factory: Callable[..., Any] = UInput,
        settle_delay: float = 0.15,
        selector_factory: Callable[[], selectors.BaseSelector] = selectors.DefaultSelector,
        drain_limit: int = DRAIN_LIMIT,
    ) -> None:
        self.source_path = source_path
        self.tracker = tracker or KeyboardTracker()
        self._uinput_factory = uinput_factory
        self._settle_delay = settle_delay
        self._selector_factory = selector_factory
        self._drain_limit = drain_limit
        self.state = ChordState()
        self.source: Any = None
        self.virtuals: VirtualDevices | None = None
        self._mirror_buffer: list[Event] = []
        self._running = True
        self._grabbed = False
        self._grab_time: float = 0.0
        self._pointer_discard: bool = False

    def _emit_chord_actions(self, actions: ChordActions) -> None:
        if self.virtuals is None:
            return
        if actions.chord_down:
            write_button(self.virtuals.chord, BTN_RIGHT, 1)
            LOGGER.info("resize chord started")
        if actions.chord_up:
            write_button(self.virtuals.chord, BTN_RIGHT, 0)
            LOGGER.info("resize chord ended")

    def _flush_mirror(self) -> None:
        if self.virtuals is None or not self._mirror_buffer:
            return
        write_events(self.virtuals.mirror, self._mirror_buffer)
        self._mirror_buffer.clear()

    def _drain_source(self) -> list[InputEvent]:
        """Discard pre-grab queued frames and keep post-grab frames for replay.

        Evdev timestamps default to CLOCK_REALTIME; frames whose events are all
        stamped at or after ``_grab_time`` (captured right after EVIOCGRAB)
        arrived after the grab and were not seen by the compositor. No pre-grab
        slop is applied: events in the microsecond gap between the kernel grab
        and the timestamp read are conservatively discarded rather than
        duplicating compositor input. Whole frames (including SYN_REPORT) and
        SYN_DROPPED markers are preserved for post-grab replay.
        """
        if self.source is None:
            return []
        cutoff = self._grab_time
        post_grab: list[InputEvent] = []
        frame: list[InputEvent] = []
        frame_all_post = True
        reads = 0

        def event_time(event: InputEvent) -> float:
            return event.sec + event.usec / 1_000_000

        for _ in range(self._drain_limit):
            reads += 1
            try:
                # evdev.InputDevice.read() is a generator; drain its iteration.
                count = 0
                for event in self.source.read():
                    count += 1
                    if event.type == ecodes.EV_SYN:
                        if event.code == ecodes.SYN_DROPPED:
                            if event_time(event) >= cutoff:
                                post_grab.append(event)
                            frame.clear()  # SYN_DROPPED invalidates pending events.
                            frame_all_post = True
                        elif event.code == ecodes.SYN_REPORT:
                            if frame and frame_all_post and event_time(event) >= cutoff:
                                post_grab.extend(frame)
                                post_grab.append(event)
                            frame.clear()
                            frame_all_post = True
                        continue
                    if event_time(event) < cutoff:
                        frame_all_post = False
                    frame.append(event)
                if count == 0:
                    break
            except BlockingIOError:
                break
            except OSError as exc:
                raise DeviceAccessError(f"cannot drain physical device queue: {exc}") from exc
        else:
            LOGGER.warning("physical event queue still busy after %d drain reads", reads)
        if frame and frame_all_post:
            post_grab.extend(frame)
        return post_grab

    def setup(self) -> None:
        """Validate access, create uinput, grab Expert, drain stale events, seed state."""
        check_uinput_access()
        self.tracker.rescan()
        if self.tracker.inaccessible_paths:
            paths = ", ".join(sorted(self.tracker.inaccessible_paths))
            raise DeviceAccessError(
                f"keyboard devices found but unreadable ({paths}); grant input access before starting"
            )
        if not self.tracker.devices:
            LOGGER.warning("no keyboards found; running mirror-only (chord disabled)")

        self.source = find_physical_expert(source_path=self.source_path)
        # Create and settle the virtual pointers while physical input is still
        # delivered, so the compositor discovers them before events are grabbed.
        self.virtuals = create_virtual_devices(
            self.source,
            uinput_factory=self._uinput_factory,
            settle_delay=self._settle_delay,
        )
        grab_source(self.source)
        self._grabbed = True
        self._grab_time = time.time()
        # Sample held buttons immediately after the grab, before draining:
        # a press arriving after drain's final EAGAIN must not be seeded, or
        # its queued press would be suppressed as a duplicate in the main loop.
        sample_after_grab = source_held_buttons(self.source)
        post_grab = self._drain_source()
        # Buttons pressed inside post-grab replay may already appear in the
        # sample; exclude them so their presses are not suppressed on replay.
        replay_pressed = {
            event.code for event in post_grab if event.type == ecodes.EV_KEY and event.value != 0
        }
        self.state.seed_held_buttons(sample_after_grab - replay_pressed)
        if post_grab:
            LOGGER.debug("replaying %d post-grab physical events", len(post_grab))
            self.handle_physical_events(post_grab)

    def handle_physical_events(self, events: Iterable[InputEvent]) -> None:
        """Translate a batch of physical events into mirror/chord uinput writes."""
        modifiers = self.tracker.modifiers()
        for event in events:
            if event.type == ecodes.EV_SYN:
                if event.code == ecodes.SYN_DROPPED:
                    self._flush_mirror()
                    self.tracker.resync_all()
                    modifiers = self.tracker.modifiers()
                    held = source_held_buttons(self.source) if self.source is not None else ()
                    actions = self.state.resync(held)
                    self._emit_chord_actions(actions)
                    self._mirror_buffer.extend(actions.mirror_events)
                    self._flush_mirror()
                    self._emit_chord_actions(self.state.update_modifiers(modifiers))
                    self._pointer_discard = True
                elif event.code == ecodes.SYN_REPORT:
                    self._flush_mirror()
                    self._pointer_discard = False
                continue
            if self._pointer_discard:
                continue  # Discard stale events across batches until SYN_REPORT.
            actions = self.state.process_event(event.type, event.code, event.value, modifiers)
            self._emit_chord_actions(actions)
            self._mirror_buffer.extend(actions.mirror_events)
        self._flush_mirror()

    @staticmethod
    def _unregister_keyboard_fds(selector: selectors.BaseSelector, keyboard_fds: set[int]) -> None:
        """Unregister keyboard interests before any device can be closed/reused."""
        for fd in list(keyboard_fds):
            with contextlib.suppress(KeyError, ValueError, OSError):
                selector.unregister(fd)
        keyboard_fds.clear()

    def _register_keyboard_fds(
        self, selector: selectors.BaseSelector, keyboard_fds: set[int]
    ) -> None:
        for fd in self.tracker.fds():
            if fd not in keyboard_fds:
                selector.register(fd, selectors.EVENT_READ, "keyboard")
                keyboard_fds.add(fd)

    def run(self) -> None:
        """Run the select loop until shutdown or physical device disappearance."""
        selector = self._selector_factory()
        keyboard_fds: set[int] = set()
        try:
            selector.register(self.source.fileno(), selectors.EVENT_READ, "source")
            self._register_keyboard_fds(selector, keyboard_fds)
            next_rescan = time.monotonic() + self.tracker.rescan_interval
            LOGGER.info("evdev-remap running")

            while self._running:
                timeout = max(0.0, min(MAX_LOOP_TIMEOUT, next_rescan - time.monotonic()))
                ready = selector.select(timeout)
                keyboard_ready: list[int] = []
                source_ready = False
                for key, _ in ready:
                    if key.data == "source":
                        source_ready = True
                    else:
                        keyboard_ready.append(key.fd)

                if keyboard_ready:
                    # Keyboard poll or rescan may close an fd and open a new
                    # device on the same fd number: rebuild interests around it.
                    self._unregister_keyboard_fds(selector, keyboard_fds)
                    self.tracker.poll_events(keyboard_ready)
                    self._emit_chord_actions(self.state.update_modifiers(self.tracker.modifiers()))
                    self._register_keyboard_fds(selector, keyboard_fds)

                if source_ready:
                    try:
                        # read() is a generator: OSError can occur during iteration.
                        events = self.source.read()
                        self.handle_physical_events(events)
                    except OSError as exc:
                        LOGGER.error("physical device disconnected: %s", exc)
                        break

                if time.monotonic() >= next_rescan:
                    self._unregister_keyboard_fds(selector, keyboard_fds)
                    changed = self.tracker.rescan()
                    self._register_keyboard_fds(selector, keyboard_fds)
                    if self.tracker.inaccessible_paths:
                        LOGGER.warning(
                            "unreadable keyboards: %s", sorted(self.tracker.inaccessible_paths)
                        )
                        self._emit_chord_actions(self.state.cancel())
                    if changed:
                        self._emit_chord_actions(
                            self.state.update_modifiers(self.tracker.modifiers())
                        )
                    next_rescan = time.monotonic() + self.tracker.rescan_interval
        finally:
            selector.close()

    def shutdown(self) -> None:
        """Cancel chord, ungrab and close all devices."""
        with contextlib.suppress(OSError):
            self._emit_chord_actions(self.state.cancel())
        with contextlib.suppress(OSError):
            self._flush_mirror()
        if self.source is not None:
            if self._grabbed:
                release_source(self.source)
                self._grabbed = False
            with contextlib.suppress(OSError):
                self.source.close()
        if self.virtuals is not None:
            close_virtual_devices(self.virtuals)
        self.tracker.close()
        LOGGER.info("evdev-remap stopped")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point: --verbose, --source PATH (foreground only)."""
    parser = argparse.ArgumentParser(
        description="Kensington Expert Mouse Super+Ctrl+LMB resize chord daemon"
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="debug logging")
    parser.add_argument("--source", metavar="PATH", help="explicit physical event node")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    daemon = Daemon(source_path=args.source)
    previous: dict[int, Any] = {}

    def _stop(signum: int, _frame: Any) -> None:
        LOGGER.info("shutdown signal received")
        daemon._running = False

    try:
        with instance_lock():
            for sig in (signal.SIGTERM, signal.SIGINT):
                previous[sig] = signal.signal(sig, _stop)
            try:
                daemon.setup()
                daemon.run()
            finally:
                for sig, handler in previous.items():
                    signal.signal(sig, handler)
                daemon.shutdown()
    except (DeviceAccessError, devices.DeviceNotFoundError, OSError) as exc:
        LOGGER.error("startup failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
