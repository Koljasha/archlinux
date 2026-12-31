#!/usr/bin/env python3
"""Toggle or report the i3/sway tiling layout, including while windows are cascaded."""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from typing import Any

import wm_floating as wf


def _focus_context(
    tree: Mapping[str, Any], sway: bool
) -> tuple[Mapping[str, Any] | None, Mapping[str, Any] | None]:
    """Return the focused workspace and window node, or (None, None)."""
    ws, _ancestors, focused = wf.i3_workspace_state(tree, sway)
    if ws is None or focused is None:
        return None, None
    return ws, focused


def _toggle_command(sway: bool) -> str:
    """Return the exact W-w layout command for the WM (order matters)."""
    return "layout toggle split tabbed" if sway else "layout toggle tabbed split"


def toggle(sway: bool) -> bool:
    """Apply W-w; while cascaded, toggle the stored layout instead of the WM."""
    tool = "swaymsg" if sway else "i3-msg"
    wm = "sway" if sway else "i3"
    tree = wf.run_json([tool, "-t", "get_tree"])
    ws, focused = _focus_context(tree, sway)
    if ws is None or focused is None:
        return False
    ws_id = wf.float_layout_ws_id(ws)
    is_floating = focused.get("floating") in wf.FLOAT_ON
    state = wf.read_float_layout_state(wm, ws_id) if is_floating else None
    if state is not None and str(wf.i3_window_id(focused)) in wf.float_layout_ids(state):
        new_layout = state["split"] if state["layout"] in ("tabbed", "stacked") else "tabbed"
        wf.write_float_layout_state(wm, ws_id, new_layout, state["split"], state["ids"])
        print(new_layout)
        return True
    if is_floating:
        tiled = next(
            (
                node
                for node in wf.i3_ws_windows(ws, sway)
                if node.get("floating") not in wf.FLOAT_ON and not node.get("fullscreen_mode")
            ),
            None,
        )
        if tiled is None:
            return False
        try:
            wf.run_i3_command(
                f'[con_id="{wf.i3_window_id(tiled)}"] {_toggle_command(sway)}', tool=tool
            )
        except wf.ToggleError:
            return False
        return True
    wf.run_i3_command(_toggle_command(sway), tool=tool)
    return True


def state(sway: bool) -> str | None:
    """Return the stored layout while the focused cascaded window is floating."""
    wm = "sway" if sway else "i3"
    if not wf.float_layout_state_files(wm):
        return None
    tool = "swaymsg" if sway else "i3-msg"
    tree = wf.run_json([tool, "-t", "get_tree"])
    ws, focused = _focus_context(tree, sway)
    if ws is None or focused is None or focused.get("floating") not in wf.FLOAT_ON:
        return None
    saved = wf.read_float_layout_state(wm, wf.float_layout_ws_id(ws))
    if saved is None or str(wf.i3_window_id(focused)) not in wf.float_layout_ids(saved):
        return None
    return str(saved["layout"])


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, hold the per-WM lock, and report errors on stderr."""
    args = list(sys.argv[1:] if argv is None else argv)
    if (
        len(args) not in (1, 2)
        or args[0] not in ("i3", "sway")
        or (len(args) == 2 and args[1] not in ("toggle", "state"))
    ):
        print("usage: floating-layout.py <i3|sway> [toggle|state]", file=sys.stderr)
        return 2
    wm = args[0]
    action = args[1] if len(args) == 2 else "toggle"
    try:
        with wf.wm_lock(wm):
            if action == "state":
                layout = state(sway=wm == "sway")
                if layout:
                    print(layout)
                return 0
            return 0 if toggle(sway=wm == "sway") else 1
    except (wf.ToggleError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"floating-layout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
