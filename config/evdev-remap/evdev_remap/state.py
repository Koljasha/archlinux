"""Pure chord state machine: physical pointer events to mirror/chord actions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from evdev import ecodes

from .constants import BTN_LEFT, MOTION_CODES, SCROLL_BUTTON

Event = tuple[int, int, int]  # (evdev type, code, value)


@dataclass(frozen=True)
class Modifiers:
    """Aggregated modifier state from all keyboards."""

    super_key: bool = False
    shift: bool = False
    ctrl: bool = False
    alt: bool = False

    def chord_eligible(self, scroll_down: bool = False) -> bool:
        """True when Super+Ctrl (without Shift/Alt) and no scroll button is held."""
        return self.super_key and self.ctrl and not self.shift and not self.alt and not scroll_down


@dataclass
class ChordActions:
    """Abstract actions emitted for one input frame or event."""

    mirror_events: list[Event] = field(default_factory=list)
    chord_down: bool = False
    chord_up: bool = False

    def extend(self, other: ChordActions) -> None:
        self.mirror_events.extend(other.mirror_events)
        self.chord_down = self.chord_down or other.chord_down
        self.chord_up = self.chord_up or other.chord_up


class ChordState:
    """Decide when LMB under Super+Ctrl becomes a synthetic resize chord (BTN_RIGHT).

    No I/O: callers supply physical pointer events and current modifiers and
    write the returned actions to the mirror and chord uinput devices.

    Button bookkeeping maintains three sets:
    * ``_buttons_down``: physical buttons currently held (for eligibility and
      duplicate press suppression);
    * ``_mirrored_down``: buttons whose down state the compositor has on the
      mirror (mirrored press emitted, or held before the grab) — their releases
      must always be forwarded so the mirror never stays stuck;
    * ``_swallowed``: buttons whose physical press was suppressed (chord LMB,
      or any button pressed during the chord) — their releases stay swallowed.
    """

    def __init__(self) -> None:
        self.in_chord: bool = False
        self._buttons_down: set[int] = set()
        self._mirrored_down: set[int] = set()
        self._swallowed: set[int] = set()

    def seed_held_buttons(self, codes: Iterable[int]) -> None:
        """Record buttons already held before grabbing (no press synthesized)."""
        self._buttons_down.update(codes)
        self._mirrored_down.update(codes)

    def update_modifiers(self, modifiers: Modifiers) -> ChordActions:
        """Cancel an active chord if a required modifier was released."""
        if self.in_chord and not (modifiers.super_key and modifiers.ctrl):
            return self.cancel()
        return ChordActions()

    def cancel(self) -> ChordActions:
        """Emit chord_up if active (shutdown, device removal)."""
        if not self.in_chord:
            return ChordActions()
        self.in_chord = False
        # Swallowed buttons stay swallowed; mirrored-held releases stay forwarded.
        return ChordActions(chord_up=True)

    def resync(self, held_buttons: Iterable[int] = ()) -> ChordActions:
        """Drop uncertain button state after SYN_DROPPED and re-seed from hardware."""
        actions = self.cancel()
        held = set(held_buttons)
        # A mirrored button no longer physically held must be released on the
        # mirror, otherwise it stays stuck down.
        actions.mirror_events.extend(
            (ecodes.EV_KEY, code, 0) for code in sorted(self._mirrored_down - held)
        )
        self._buttons_down = held
        self._mirrored_down &= held
        self._swallowed &= held
        return actions

    def process_event(
        self,
        ev_type: int,
        code: int,
        value: int,
        modifiers: Modifiers,
    ) -> ChordActions:
        """Process one physical pointer event and return abstract actions."""
        if self.in_chord:
            return self._process_chord_event(ev_type, code, value)
        if ev_type == ecodes.EV_KEY:
            return self._process_button_event(code, value, modifiers)
        if ev_type == ecodes.EV_REL:
            return ChordActions(mirror_events=[(ev_type, code, value)])
        return ChordActions()

    def _process_chord_event(
        self,
        ev_type: int,
        code: int,
        value: int,
    ) -> ChordActions:
        actions = ChordActions()
        if ev_type == ecodes.EV_KEY:
            if value == 0:
                self._buttons_down.discard(code)
                if code in self._swallowed:
                    self._swallowed.discard(code)
                    if code == BTN_LEFT:
                        self.in_chord = False
                        actions.chord_up = True
                elif code in self._mirrored_down:
                    # Button was mirrored down before the chord started.
                    self._mirrored_down.discard(code)
                    actions.mirror_events.append((ecodes.EV_KEY, code, 0))
                return actions
            self._buttons_down.add(code)
            # Duplicate presses of an already-mirrored held button are ignored
            # (never mark them swallowed, or their release would be dropped).
            if code not in self._mirrored_down:
                self._swallowed.add(code)
            return actions
        if ev_type == ecodes.EV_REL and code in MOTION_CODES:
            actions.mirror_events.append((ev_type, code, value))
        return actions

    def _process_button_event(
        self,
        code: int,
        value: int,
        modifiers: Modifiers,
    ) -> ChordActions:
        was_down = code in self._buttons_down
        if value == 0:
            self._buttons_down.discard(code)
        else:
            self._buttons_down.add(code)

        if code in self._swallowed:
            if value == 0:
                self._swallowed.discard(code)
            return ChordActions()

        # Never synthesize a press (or repeat) for a button already held.
        if was_down and value != 0:
            return ChordActions()

        if (
            code == BTN_LEFT
            and value == 1
            and not was_down
            and modifiers.chord_eligible(scroll_down=SCROLL_BUTTON in self._buttons_down)
        ):
            self.in_chord = True
            self._swallowed.add(BTN_LEFT)
            return ChordActions(chord_up=False, chord_down=True)

        if value == 0:
            self._mirrored_down.discard(code)
            return ChordActions(mirror_events=[(ecodes.EV_KEY, code, 0)])

        self._mirrored_down.add(code)
        return ChordActions(mirror_events=[(ecodes.EV_KEY, code, value)])
