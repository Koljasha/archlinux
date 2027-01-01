"""Read-only bar indicator state for the active cascade workspace.

Waybar wants JSON (``class: cascade-active`` when cascade is live on the focused
workspace, ``cascade-inactive`` otherwise); Polybar wants its own markup tags
with the active/inactive palette color plus a matching full-width underline.
All WM queries are read-only, bounded
by a short timeout, and any failure means "inactive" (yellow).
"""

from __future__ import annotations

import configparser
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import wm_cascade.state as cs
from wm_floating.i3 import is_i3_window

WAYBAR_WMS = frozenset({"niri", "hyprland", "sway"})
PROBE_WMS = WAYBAR_WMS | {"i3"}
FLOAT_ICON = ""
POLL_BUDGET = 0.55  # total wall-clock budget for one active check (all queries)
PALETTE_PATH = os.path.expanduser("~/.config/colorschemes/palette.ini")
DEFAULT_RED = "#bd2c40"
DEFAULT_YELLOW = "#ffb52a"
BAR_PADDING = "   "  # matches the 3-space format-padding of neighboring modules
Runner = Callable[[Sequence[str]], Any]


def _run_json(cmd: Sequence[str], timeout: float = POLL_BUDGET) -> Any:
    """Run a read-only WM query with a bounded timeout; None on any failure."""
    try:
        result = subprocess.run(
            list(cmd), capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def _tree_children(node: Mapping[str, Any]):
    """Yield mapping children of an i3/sway tree node, skipping malformed entries."""
    for key in ("nodes", "floating_nodes"):
        children = node.get(key)
        if isinstance(children, list):
            for child in children:
                if isinstance(child, Mapping):
                    yield child


def _focused_i3_workspace(tree: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Return the workspace containing the deepest focused i3/sway node."""
    hits: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if node.get("focused") is True:
            hits.append((node, ancestors))
        for child in _tree_children(node):
            walk(child, [*ancestors, node])

    if isinstance(tree, Mapping):
        walk(tree, [])
    for _, ancestors in reversed(hits):
        ws = next(
            (
                anc
                for anc in reversed(ancestors)
                if anc.get("type") == "workspace" and not str(anc.get("name", "")).startswith("__")
            ),
            None,
        )
        if ws is not None:
            return ws
    return None


def _probe_niri(runner: Runner) -> tuple[Any, list[str]] | None:
    workspaces = runner(["niri", "msg", "-j", "workspaces"])
    if not isinstance(workspaces, list):
        return None
    ws = next(
        (
            item
            for item in workspaces
            if isinstance(item, Mapping) and item.get("is_focused") is True
        ),
        None,
    )
    if ws is None or ws.get("id") is None:
        return None
    ws_id = ws["id"]
    windows = runner(["niri", "msg", "-j", "windows"])
    if not isinstance(windows, list):
        return None
    live = [
        str(win["id"])
        for win in windows
        if isinstance(win, Mapping)
        and win.get("id") is not None
        and win.get("workspace_id") == ws_id
    ]
    return ws_id, live


def _probe_hyprland(runner: Runner) -> tuple[Any, list[str]] | None:
    active = runner(["hyprctl", "-j", "activeworkspace"])
    if not isinstance(active, Mapping) or active.get("id") is None:
        return None
    ws_id = active["id"]
    clients = runner(["hyprctl", "-j", "clients"])
    if not isinstance(clients, list):
        return None
    live = [
        str(client["address"])
        for client in clients
        if isinstance(client, Mapping)
        and client.get("address") is not None
        and isinstance(client.get("workspace"), Mapping)
        and client["workspace"].get("id") == ws_id
    ]
    return ws_id, live


def _probe_i3_family(wm: str, runner: Runner) -> tuple[Any, list[str]] | None:
    tool = "swaymsg" if wm == "sway" else "i3-msg"
    tree = runner([tool, "-t", "get_tree"])
    if not isinstance(tree, Mapping):
        return None
    ws = _focused_i3_workspace(tree)
    if ws is None:
        return None
    sway = wm == "sway"
    live: list[str] = []

    def walk(node: Mapping[str, Any]) -> None:
        if is_i3_window(node, sway):
            wid = node.get("con_id") or node.get("id")
            if wid is not None:
                live.append(str(wid))
        for child in _tree_children(node):
            walk(child)

    walk(ws)
    return cs.float_layout_ws_id(ws), live


def cascade_active(
    wm: str,
    *,
    runner: Runner | None = None,
    session: str | None = None,
    budget: float = POLL_BUDGET,
) -> bool:
    """True when valid cascade state exists for the focused workspace of wm.

    All WM queries share one wall-clock deadline; the first failure or timeout
    short-circuits to inactive.
    """
    if wm not in PROBE_WMS:
        return False
    deadline = time.monotonic() + max(0.0, budget)
    if runner is None:

        def run(cmd: Sequence[str]) -> Any:
            remaining = deadline - time.monotonic()
            if remaining < 0.01:
                return None
            return _run_json(cmd, remaining)
    else:

        def run(cmd: Sequence[str]) -> Any:
            if time.monotonic() >= deadline:
                return None
            return runner(cmd)

    probe = {
        "niri": _probe_niri,
        "hyprland": _probe_hyprland,
        "i3": lambda r: _probe_i3_family("i3", r),
        "sway": lambda r: _probe_i3_family("sway", r),
    }[wm]
    try:
        found = probe(run)
        if found is None:
            return False
        ws_id, live = found
        return cs.is_active(wm, ws_id, session=session, live=live)
    except Exception:  # noqa: BLE001 - malformed WM JSON must never break the bar
        return False


def waybar_output(
    wm: str, *, runner: Runner | None = None, session: str | None = None
) -> dict[str, str]:
    """Return Waybar custom/float JSON payload for wm."""
    active = cascade_active(wm, runner=runner, session=session)
    return {
        "text": FLOAT_ICON,
        "class": "cascade-active" if active else "cascade-inactive",
    }


def _palette_color(key: str, default: str, path: str | None = None) -> str:
    """Read one color from palette.ini; fall back to the documented palette hex."""
    palette = configparser.ConfigParser(interpolation=None)
    try:
        if palette.read(path or PALETTE_PATH) and key in palette["colors"]:
            return palette["colors"][key]
    except (configparser.Error, OSError, KeyError):
        pass
    return default


def polybar_output(*, active: bool, palette_path: str | None = None) -> str:
    """Return full-width Polybar label with one underline color for padding and icon.

    Polybar applies format-padding outside the label, so inline formatting tags
    cannot recolor it. The padding lives inside the tag span instead; leading
    tags keep Polybar from trimming the surrounding spaces.
    """
    key, default = ("red", DEFAULT_RED) if active else ("yellow", DEFAULT_YELLOW)
    color = _palette_color(key, default, palette_path)
    return f"%{{F{color}}}%{{u{color}}}%{{+u}}{BAR_PADDING}{FLOAT_ICON}{BAR_PADDING}%{{-u}}%{{F-}}"


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "waybar" and args[1] in WAYBAR_WMS:
        print(json.dumps(waybar_output(args[1]), ensure_ascii=False))
        return 0
    if args == ["polybar", "i3"]:
        print(polybar_output(active=cascade_active("i3")))
        return 0
    print(
        "usage: wm-cascade.sh bar-state waybar <niri|hyprland|sway> | bar-state polybar i3",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
