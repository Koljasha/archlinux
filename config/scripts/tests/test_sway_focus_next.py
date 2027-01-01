#!/usr/bin/env python3
"""Offline tests for Sway Alt-Tab cascade cycling (wm_cascade.focus_next)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from listener_support import (
    OUTPUT,
    ListenerFixture,
    make_window,
)

import wm_cascade.focus_next as fn


def floating_tree(
    floating_ids: list[int],
    focused_id: int | None,
    *,
    excluded_ids: set[int] | None = None,
    fullscreen_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Build a Sway tree with floating windows in bottom→top stacking order."""
    excluded_ids = excluded_ids or set()
    fullscreen_ids = fullscreen_ids or set()
    ws: dict[str, Any] = {
        "type": "workspace",
        "id": 4,
        "name": "1: term",
        "layout": "tabbed",
        "output": "eDP-1",
        "focused": True,
        "nodes": [
            make_window(30, True, focused=focused_id is None or focused_id not in floating_ids)
        ],
        "floating_nodes": [
            make_window(
                cid,
                True,
                focused=cid == focused_id,
                floating=True,
                fullscreen=cid in fullscreen_ids,
                app="ueberzugpp_overlay" if cid in excluded_ids else "Alacritty",
            )
            for cid in floating_ids
        ],
    }
    return {
        "type": "root",
        "layout": "none",
        "nodes": [{"type": "output", "name": "eDP-1", "rect": dict(OUTPUT["rect"]), "nodes": [ws]}],
    }


class SwayFocusNextTest(ListenerFixture):
    """Exercise Alt-Tab command selection and the wm-cascade.sh focus-next CLI."""

    def put_tree(self, tree: dict[str, Any]) -> None:
        self.mutate_wm_state(lambda data: data.update(tree=tree))

    def floating_order(self) -> list[int]:
        ws = self.read_wm_state()["tree"]["nodes"][0]["nodes"][0]
        return [node["id"] for node in ws["floating_nodes"]]

    def helper(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(SCRIPTS / "wm-cascade.sh"), "focus-next", *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_cascade_active_cycles_and_wraps_with_raise(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway", ids=("40", "41", "42"))
        self.put_tree(floating_tree([40, 41, 42], focused_id=41))
        result = self.helper("sway")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cmds(), ["[con_id=42] focus"])
        self.assertEqual(self.floating_order(), [40, 41, 42])

        # Topmost (last) wraps to first; [con_id=...] focus raises it to top.
        result = self.helper("sway")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cmds(), ["[con_id=42] focus", "[con_id=40] focus"])
        self.assertEqual(self.floating_order(), [41, 42, 40])

        # Two more presses continue through the updated stacking order.
        self.assertEqual(self.helper("sway").returncode, 0)
        self.assertEqual(self.helper("sway").returncode, 0)
        self.assertEqual(
            self.cmds(),
            ["[con_id=42] focus", "[con_id=40] focus", "[con_id=41] focus", "[con_id=42] focus"],
        )

    def test_no_cascade_uses_native_focus_next(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.put_tree(floating_tree([40, 41], focused_id=40))
        self.assertEqual(fn.next_focus_command(self.read_wm_state()["tree"]), "focus next")
        self.assertEqual(self.helper("sway").returncode, 0)
        self.assertEqual(self.cmds(), ["focus next"])

        # Stamped session mismatch also makes cascade inactive.
        self.seed("sway", ids=("40", "41"), session="other-session")
        self.assertEqual(fn.next_focus_command(self.read_wm_state()["tree"]), "focus next")

    def test_focused_not_found_and_excluded_windows(self) -> None:
        self.start_server("sway")
        self.set_wm_state("swaymsg")
        self.seed("sway", ids=("40", "41", "42", "43", "44"))
        cases = (
            ("tiled_focused", floating_tree([40, 41, 42, 43, 44], focused_id=None), 44),
            (
                "unknown_focused",
                floating_tree([40, 41, 42, 43, 44], focused_id=99),
                44,
            ),
            (
                "excluded_and_fullscreen",
                floating_tree(
                    [40, 41, 42, 43, 44],
                    focused_id=41,
                    excluded_ids={43},
                    fullscreen_ids={44},
                ),
                42,
            ),
        )
        for name, tree, expected in cases:
            with self.subTest(case=name):
                self.mutate_wm_state(lambda data, t=tree: data.update(tree=t))
                self.assertEqual(
                    fn.next_focus_command(self.read_wm_state()["tree"]),
                    f"[con_id={expected}] focus",
                )
        # State ids not present in the tree are not targeted either.
        self.put_tree(floating_tree([40, 41], focused_id=40))
        self.assertEqual(fn.next_focus_command(self.read_wm_state()["tree"]), "[con_id=41] focus")

    def test_usage_rejects_other_wms(self) -> None:
        self.set_wm_state("swaymsg")
        self.assertEqual(self.helper().returncode, 2)
        self.assertEqual(self.helper("i3").returncode, 2)
        self.assertEqual(self.helper("sway", "extra").returncode, 2)
        self.assertEqual(self.cmds(), [])


if __name__ == "__main__":
    unittest.main()
