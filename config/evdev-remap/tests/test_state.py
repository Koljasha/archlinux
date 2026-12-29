"""Transition matrix for the pure chord state machine."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evdev import ecodes

from evdev_remap.constants import (
    BTN_EXTRA,
    BTN_LEFT,
    BTN_MIDDLE,
    BTN_RIGHT,
    BTN_SIDE,
    SCROLL_BUTTON,
)
from evdev_remap.state import ChordState, Modifiers

ELIGIBLE = Modifiers(super_key=True, ctrl=True)
REL = ecodes.EV_REL
KEY = ecodes.EV_KEY
SYN = ecodes.EV_SYN


class ModifiersTests(unittest.TestCase):
    def test_exact_eligibility(self) -> None:
        # Super+Ctrl accepted; Shift/Alt never allowed; each required key alone is not enough.
        self.assertTrue(ELIGIBLE.chord_eligible())
        self.assertFalse(ELIGIBLE.chord_eligible(scroll_down=True))
        self.assertFalse(Modifiers(super_key=True, ctrl=True, shift=True).chord_eligible())
        self.assertFalse(Modifiers(super_key=True, ctrl=True, alt=True).chord_eligible())
        self.assertFalse(Modifiers(super_key=True, shift=True).chord_eligible())
        self.assertFalse(Modifiers(super_key=True).chord_eligible())
        self.assertFalse(Modifiers(ctrl=True).chord_eligible())
        self.assertFalse(Modifiers(shift=True).chord_eligible())

    def test_reverse_modifier_combinations_are_all_rejected(self) -> None:
        for rejected in (
            Modifiers(super_key=True, shift=True),  # old chord
            Modifiers(super_key=True, ctrl=True, shift=True),  # Shift forces proportional resize
            Modifiers(super_key=True, ctrl=True, alt=True),
            Modifiers(super_key=True),
            Modifiers(ctrl=True),
        ):
            with self.subTest(modifiers=rejected):
                self.assertFalse(rejected.chord_eligible())


class ChordStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = ChordState()

    def test_normal_state_mirrors_all_pointer_events(self) -> None:
        events = [
            (REL, ecodes.REL_X, 5),
            (REL, ecodes.REL_Y, -3),
            (REL, ecodes.REL_WHEEL, 1),
            (REL, ecodes.REL_WHEEL_HI_RES, 120),
            (KEY, BTN_LEFT, 1),
            (KEY, BTN_LEFT, 0),
            (KEY, BTN_RIGHT, 1),
            (KEY, BTN_RIGHT, 0),
            (KEY, BTN_MIDDLE, 1),
            (KEY, BTN_SIDE, 1),
            (KEY, BTN_EXTRA, 0),
        ]
        for ev_type, code, value in events:
            with self.subTest(event=(ev_type, code, value)):
                result = self.state.process_event(ev_type, code, value, Modifiers())
                self.assertEqual(result.mirror_events, [(ev_type, code, value)])
                self.assertFalse(result.chord_down)
                self.assertFalse(result.chord_up)

    def test_non_pointer_types_are_not_forwarded(self) -> None:
        for ev_type in (ecodes.EV_MSC, ecodes.EV_LED, ecodes.EV_REP):
            result = self.state.process_event(ev_type, 1, 1, Modifiers())
            self.assertEqual(result.mirror_events, [])

    def test_eligible_lmb_starts_chord_and_suppresses_physical_lmb(self) -> None:
        result = self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertEqual(result.mirror_events, [])
        self.assertTrue(result.chord_down)
        self.assertFalse(result.chord_up)
        self.assertTrue(self.state.in_chord)

    def test_ineligible_lmb_mirrors_and_later_modifiers_do_not_start_chord(self) -> None:
        press = self.state.process_event(KEY, BTN_LEFT, 1, Modifiers())
        self.assertEqual(press.mirror_events, [(KEY, BTN_LEFT, 1)])
        self.assertFalse(press.chord_down)
        # Modifiers arrive while the physical LMB is still held: no chord.
        self.assertFalse(self.state.update_modifiers(ELIGIBLE).chord_down)
        self.assertEqual(
            self.state.process_event(REL, ecodes.REL_X, 3, ELIGIBLE).mirror_events,
            [(REL, ecodes.REL_X, 3)],
        )
        self.assertEqual(
            self.state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).mirror_events,
            [(KEY, BTN_LEFT, 0)],
        )
        self.assertFalse(self.state.in_chord)
        # A fresh press under the same modifiers does start the chord.
        self.assertTrue(self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE).chord_down)

    def test_shift_or_alt_at_lmb_press_blocks_chord(self) -> None:
        for extra in (
            Modifiers(super_key=True, ctrl=True, shift=True),
            Modifiers(super_key=True, ctrl=True, alt=True),
            Modifiers(super_key=True, shift=True),
            Modifiers(super_key=True),
            Modifiers(ctrl=True),
        ):
            with self.subTest(modifiers=extra):
                state = ChordState()
                result = state.process_event(KEY, BTN_LEFT, 1, extra)
                self.assertFalse(result.chord_down)
                self.assertEqual(result.mirror_events, [(KEY, BTN_LEFT, 1)])
                self.assertFalse(state.in_chord)

    def test_scroll_held_blocks_chord(self) -> None:
        self.state.process_event(KEY, SCROLL_BUTTON, 1, Modifiers())
        result = self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertFalse(result.chord_down)
        self.assertEqual(result.mirror_events, [(KEY, BTN_LEFT, 1)])

    def test_active_chord_forwards_motion_only_and_swallows_buttons_and_wheel(self) -> None:
        self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertEqual(
            self.state.process_event(REL, ecodes.REL_X, 7, ELIGIBLE).mirror_events,
            [(REL, ecodes.REL_X, 7)],
        )
        self.assertEqual(
            self.state.process_event(REL, ecodes.REL_Y, -4, ELIGIBLE).mirror_events,
            [(REL, ecodes.REL_Y, -4)],
        )
        for code in (BTN_RIGHT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA):
            for value in (1, 0):
                result = self.state.process_event(KEY, code, value, ELIGIBLE)
                self.assertEqual(result.mirror_events, [], (code, value))
                self.assertFalse(result.chord_up)
        for code in (ecodes.REL_WHEEL, ecodes.REL_WHEEL_HI_RES, ecodes.REL_HWHEEL):
            result = self.state.process_event(REL, code, 3, ELIGIBLE)
            self.assertEqual(result.mirror_events, [])

    def test_lmb_release_ends_chord_without_mirror_release(self) -> None:
        self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        result = self.state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE)
        self.assertTrue(result.chord_up)
        self.assertFalse(result.chord_down)
        self.assertEqual(result.mirror_events, [])
        self.assertFalse(self.state.in_chord)
        self.assertEqual(
            self.state.process_event(REL, ecodes.REL_X, 2, ELIGIBLE).mirror_events,
            [(REL, ecodes.REL_X, 2)],
        )
        self.assertEqual(
            self.state.process_event(KEY, BTN_LEFT, 1, Modifiers()).mirror_events,
            [(KEY, BTN_LEFT, 1)],
        )

    def test_buttons_pressed_during_chord_stay_swallowed_until_release(self) -> None:
        self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertEqual(self.state.process_event(KEY, BTN_MIDDLE, 1, ELIGIBLE).mirror_events, [])
        self.assertTrue(self.state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).chord_up)
        self.assertEqual(self.state.process_event(KEY, BTN_MIDDLE, 0, ELIGIBLE).mirror_events, [])
        self.assertEqual(
            self.state.process_event(KEY, BTN_MIDDLE, 1, Modifiers()).mirror_events,
            [(KEY, BTN_MIDDLE, 1)],
        )

    def test_super_or_ctrl_release_mid_chord_cancels_and_keeps_lmb_swallowed(self) -> None:
        for release_mods in (
            Modifiers(ctrl=True),
            Modifiers(super_key=True),
            Modifiers(),
        ):
            with self.subTest(modifiers=release_mods):
                state = ChordState()
                state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
                actions = state.update_modifiers(release_mods)
                self.assertTrue(actions.chord_up)
                self.assertFalse(state.in_chord)
                self.assertEqual(
                    state.process_event(KEY, BTN_LEFT, 0, release_mods).mirror_events,
                    [],
                )
                self.assertEqual(
                    state.process_event(KEY, BTN_LEFT, 1, Modifiers()).mirror_events,
                    [(KEY, BTN_LEFT, 1)],
                )

    def test_held_before_start_does_not_synthesize_presses(self) -> None:
        state = ChordState()
        state.seed_held_buttons([BTN_RIGHT, BTN_LEFT])
        duplicate = state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertFalse(duplicate.chord_down)
        self.assertEqual(duplicate.mirror_events, [])
        self.assertEqual(
            state.process_event(KEY, BTN_LEFT, 0, Modifiers()).mirror_events,
            [(KEY, BTN_LEFT, 0)],
        )
        self.assertFalse(state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE).chord_down)

    def test_pre_held_non_scroll_button_release_during_chord_is_forwarded(self) -> None:
        state = ChordState()
        state.process_event(KEY, BTN_MIDDLE, 1, Modifiers())  # mirrored down
        chord_start = state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertTrue(chord_start.chord_down)
        self.assertEqual(chord_start.mirror_events, [])
        # Release of a previously mirrored button must reach the mirror.
        release = state.process_event(KEY, BTN_MIDDLE, 0, ELIGIBLE)
        self.assertEqual(release.mirror_events, [(KEY, BTN_MIDDLE, 0)])
        self.assertTrue(state.in_chord)
        # A fresh press during chord is swallowed, including its release.
        self.assertEqual(state.process_event(KEY, BTN_MIDDLE, 1, ELIGIBLE).mirror_events, [])
        self.assertEqual(state.process_event(KEY, BTN_MIDDLE, 0, ELIGIBLE).mirror_events, [])
        self.assertTrue(state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).chord_up)
        self.assertFalse(state.in_chord)

    def test_pre_held_button_release_after_chord_and_after_cancel(self) -> None:
        for cancel_first in (False, True):
            with self.subTest(cancel_first=cancel_first):
                state = ChordState()
                state.process_event(KEY, BTN_EXTRA, 1, Modifiers())
                state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
                if cancel_first:
                    self.assertTrue(state.cancel().chord_up)
                else:
                    self.assertTrue(state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).chord_up)
                release = state.process_event(KEY, BTN_EXTRA, 0, ELIGIBLE)
                self.assertEqual(release.mirror_events, [(KEY, BTN_EXTRA, 0)])
                self.assertFalse(state.in_chord)
                # After release, a fresh press mirrors normally again.
                self.assertEqual(
                    state.process_event(KEY, BTN_EXTRA, 1, Modifiers()).mirror_events,
                    [(KEY, BTN_EXTRA, 1)],
                )

    def test_duplicate_press_of_mirrored_held_button_stays_mirrored(self) -> None:
        state = ChordState()
        state.process_event(KEY, BTN_SIDE, 1, Modifiers())
        state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertEqual(state.process_event(KEY, BTN_SIDE, 1, ELIGIBLE).mirror_events, [])
        self.assertTrue(state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).chord_up)
        self.assertEqual(
            state.process_event(KEY, BTN_SIDE, 0, ELIGIBLE).mirror_events, [(KEY, BTN_SIDE, 0)]
        )

    def test_resync_releases_stuck_mirror_buttons_and_keeps_swallowed(self) -> None:
        state = ChordState()
        state.process_event(KEY, BTN_MIDDLE, 1, Modifiers())
        state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        state.process_event(KEY, BTN_SIDE, 1, ELIGIBLE)  # swallowed during chord
        # BTN_MIDDLE no longer held, BTN_SIDE still held, BTN_LEFT still held.
        actions = state.resync([BTN_LEFT, BTN_SIDE])
        self.assertTrue(actions.chord_up)
        self.assertEqual(actions.mirror_events, [(KEY, BTN_MIDDLE, 0)])
        self.assertEqual(state.process_event(KEY, BTN_SIDE, 0, ELIGIBLE).mirror_events, [])
        self.assertEqual(state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).mirror_events, [])

    def test_cancel_and_resync(self) -> None:
        self.assertFalse(self.state.cancel().chord_up)
        self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        self.assertTrue(self.state.cancel().chord_up)
        self.assertFalse(self.state.in_chord)
        self.assertFalse(self.state.cancel().chord_up)
        # Swallowed LMB stays swallowed until physical release after cancel.
        self.assertEqual(self.state.process_event(KEY, BTN_LEFT, 0, ELIGIBLE).mirror_events, [])
        self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE)
        result = self.state.resync([BTN_RIGHT])
        self.assertTrue(result.chord_up)
        self.assertFalse(self.state.in_chord)
        self.assertFalse(self.state.process_event(KEY, BTN_LEFT, 1, ELIGIBLE).chord_down)


if __name__ == "__main__":
    unittest.main()
