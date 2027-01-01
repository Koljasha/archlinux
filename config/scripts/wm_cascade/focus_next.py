"""Sway Alt-Tab: cycle cascade floating windows, else native focus next."""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from typing import Any

import wm_cascade.state as cs
import wm_floating.common as wf
import wm_floating.i3 as wfi3

NATIVE_COMMAND = "focus next"


def _floating_candidates(ws: Mapping[str, Any], allowed: set[str]) -> list[Mapping[str, Any]]:
    """Return eligible cascade floating windows in Sway stacking order (bottom→top)."""
    found: list[Mapping[str, Any]] = []

    def walk(nodes: Sequence[Any]) -> None:
        for node in nodes:
            if not isinstance(node, Mapping):
                continue
            if (
                wfi3.is_i3_window(node, True)
                and not node.get("fullscreen_mode")
                and not wf.is_excluded(wfi3.i3_identifiers(node, True))
                and str(wfi3.i3_window_id(node)) in allowed
            ):
                found.append(node)
            walk(node.get("floating_nodes") or [])

    walk(ws.get("floating_nodes") or [])
    return found


def next_focus_command(tree: Any, *, session: str | None = None) -> str:
    """Return the swaymsg command for Alt-Tab on the current workspace."""
    if not isinstance(tree, Mapping):
        return NATIVE_COMMAND
    ws, _, focused = wfi3.i3_workspace_state(tree, sway=True)
    if ws is None or str(ws.get("name", "")).startswith("__"):
        return NATIVE_COMMAND
    ws_id = cs.float_layout_ws_id(ws)
    state = cs.load_state("sway", ws_id)
    if state is None:
        return NATIVE_COMMAND
    live = [str(wfi3.i3_window_id(win)) for win in wfi3.i3_ws_windows(ws, True)]
    if not cs.is_active("sway", ws_id, session=session, live=lambda _: live):
        return NATIVE_COMMAND
    allowed = cs.float_layout_ids(state).intersection(live)
    candidates = _floating_candidates(ws, allowed)
    if not candidates:
        return NATIVE_COMMAND
    focused_id = str(wfi3.i3_window_id(focused)) if focused is not None else None
    index = next(
        (idx for idx, node in enumerate(candidates) if str(wfi3.i3_window_id(node)) == focused_id),
        None,
    )
    # Sway [con_id=<id>] focus focuses AND raises the floating container.
    target = candidates[(index + 1) % len(candidates)] if index is not None else candidates[-1]
    return f"[con_id={wfi3.i3_window_id(target)}] focus"


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``wm-cascade.sh focus-next sway``."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] != "sway":
        print("usage: wm-cascade.sh focus-next sway", file=sys.stderr)
        return 2
    try:
        tree = wf.run_json(["swaymsg", "-t", "get_tree"])
        wf.run_i3_command(next_focus_command(tree), tool="swaymsg")
    except (wf.ToggleError, ValueError, OSError) as exc:
        print(f"focus-next: sway: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
