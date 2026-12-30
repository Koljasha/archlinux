#!/usr/bin/env python3
"""Toggle a focused window to/from floating with centered 75% full-output geometry."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

TIMEOUT = 3
FLOAT_SCALE = 0.75
# niri waybar: top bar height 25 + margin 1, relative to the working area.
TOP_RESERVE = 26
FLOAT_ON = frozenset({"user_on", "auto_on"})

# Extendable list of identifiers that keep their natural size when floated.
EXCLUDE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^pinentry([-].*)?$", re.IGNORECASE),
    re.compile(r"^(gnome[-]?calculator|org\.gnome\.Calculator)$", re.IGNORECASE),
    re.compile(r"^(gnome[-]?screenshot|org\.gnome\.Screenshot)$", re.IGNORECASE),
    re.compile(r"^flameshot$", re.IGNORECASE),
    re.compile(r"^ueberzugpp_.*$", re.IGNORECASE),
)
# Sway 1.12 get_tree uses "con"/"floating_con"; "view" is accepted defensively.
SWAY_WINDOW_TYPES = frozenset({"con", "floating_con", "view"})
HYPRLAND_ADDRESS = re.compile(r"^0x[0-9a-fA-F]+$")


class ToggleError(Exception):
    """Recoverable backend or IPC failure."""


def run(cmd: Sequence[str]) -> str:
    """Run a command with a short timeout, returning stripped stdout."""
    try:
        result = subprocess.run(
            list(cmd), capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ToggleError(f"{' '.join(cmd)}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise ToggleError(f"{' '.join(cmd)}: {detail or 'exit ' + str(result.returncode)}")
    return result.stdout.strip()


def run_json(cmd: Sequence[str]) -> Any:
    """Run a command and parse its JSON output."""
    raw = run(cmd)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToggleError(f"{' '.join(cmd)}: invalid JSON: {exc}") from exc


def run_i3_command(command: str, tool: str = "i3-msg") -> None:
    """Run an i3/sway command and check per-command success in its JSON reply."""
    cmd = [tool, "-t", "command", command] if tool == "swaymsg" else [tool, command]
    reply = run_json(cmd)
    if isinstance(reply, list):
        for entry in reply:
            if isinstance(entry, Mapping) and entry.get("success") is False:
                raise ToggleError(f"{tool}: {entry.get('error', 'command failed')}")
    elif isinstance(reply, Mapping) and reply.get("success") is False:
        raise ToggleError(f"{tool}: {reply.get('error', 'command failed')}")


def is_excluded(identifiers: Iterable[str | None]) -> bool:
    """Match any window identifier against the exclusion regexes."""
    return any(
        pattern.search(value) for value in identifiers if value for pattern in EXCLUDE_PATTERNS
    )


def rect_of(output: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the full output rect (not the workarea)."""
    rect = output.get("rect")
    return rect if isinstance(rect, Mapping) else output


def float_geometry(output: Mapping[str, Any]) -> tuple[int, int, int, int]:
    """Compute (width, height, x, y) for a centered 75% window on the full output."""
    rect = rect_of(output)
    ox = round(float(rect.get("x", 0)))
    oy = round(float(rect.get("y", 0)))
    ow = round(float(rect["width"]))
    oh = round(float(rect["height"]))
    width = round(FLOAT_SCALE * ow)
    height = round(FLOAT_SCALE * oh)
    return width, height, round(ox + (ow - width) / 2), round(oy + (oh - height) / 2)


def detect_wm() -> str:
    """Detect the active WM from WM_NAME / XDG_CURRENT_DESKTOP."""
    for var in ("XDG_CURRENT_DESKTOP", "WM_NAME"):
        raw = (os.environ.get(var) or "").lower()
        for name in ("hyprland", "sway", "niri", "i3"):
            if re.search(rf"(?<![a-z0-9]){name}(?![a-z0-9])", raw):
                return name
    raise ToggleError("cannot detect WM; pass i3|sway|hyprland|niri explicitly")


def find_i3_focused(
    tree: Mapping[str, Any],
) -> tuple[Mapping[str, Any], list[Mapping[str, Any]]] | None:
    """Find the deepest focused window node and its ancestor chain."""
    matches: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if node.get("focused") is True and node.get("window") is not None:
            matches.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(tree, [])
    return matches[-1] if matches else None


def backend_i3() -> None:
    """Toggle the focused i3 window; center non-excluded tiled windows at 75%."""
    tree = run_json(["i3-msg", "-t", "get_tree"])
    hit = find_i3_focused(tree)
    if hit is None:
        return
    node, ancestors = hit
    output = next(
        (
            anc
            for anc in reversed(ancestors)
            if anc.get("type") == "output" and (anc.get("rect") or {}).get("width", 0) > 0
        ),
        None,
    )
    if output is None:
        raise ToggleError("i3: cannot determine focused window output")

    props = node.get("window_properties") or {}
    identifiers = (props.get("class"), props.get("instance"), props.get("title"), node.get("name"))
    floating = node.get("floating") in FLOAT_ON
    con_id = node.get("con_id") or node["id"]
    target = f'[con_id="{con_id}"]'

    if floating or is_excluded(identifiers):
        run_i3_command(f"{target} floating toggle")
        return

    width, height, x, y = float_geometry(output)
    run_i3_command(
        f"{target} floating toggle, "
        f"resize set {width} px {height} px, "
        f"move absolute position {x} px {y} px"
    )


def find_sway_focused(
    tree: Mapping[str, Any],
) -> tuple[Mapping[str, Any], list[Mapping[str, Any]]] | None:
    """Find the deepest focused sway window node and its ancestor chain."""
    matches: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        is_window = node.get("type") in SWAY_WINDOW_TYPES and (
            node.get("window") is not None
            or node.get("app_id") is not None
            or bool(node.get("window_properties"))
        )
        if node.get("focused") is True and is_window:
            matches.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(tree, [])
    return matches[-1] if matches else None


def backend_sway() -> None:
    """Toggle the focused sway view using full logical output dimensions."""
    tree = run_json(["swaymsg", "-t", "get_tree"])
    hit = find_sway_focused(tree)
    if hit is None:
        return
    node, ancestors = hit
    outputs = run_json(["swaymsg", "-t", "get_outputs"])
    output_name = next(
        (
            anc.get("output")
            for anc in reversed(ancestors)
            if anc.get("type") == "workspace" and anc.get("output")
        ),
        None,
    )
    if output_name is None:
        workspaces = run_json(["swaymsg", "-t", "get_workspaces"])
        output_name = next(
            (ws.get("output") for ws in workspaces if ws.get("focused") is True), None
        )
    output = next((out for out in outputs if out.get("name") == output_name), None)
    if output is None:
        output = next((anc for anc in reversed(ancestors) if anc.get("type") == "output"), None)
    if output is None:
        raise ToggleError("sway: cannot determine focused view output")

    props = node.get("window_properties") or {}
    identifiers = (
        node.get("app_id"),
        props.get("class"),
        props.get("instance"),
        props.get("title"),
        node.get("name"),
    )
    floating = node.get("floating") in FLOAT_ON
    con_id = node.get("con_id") or node["id"]
    target = f'[con_id="{con_id}"]'

    if floating:
        run_i3_command(f"{target} floating disable", tool="swaymsg")
        return
    if is_excluded(identifiers):
        run_i3_command(f"{target} floating enable", tool="swaymsg")
        return

    width, height, x, y = float_geometry(output)
    run_i3_command(
        f"{target} floating enable, "
        f"resize set {width} px {height} px, "
        f"move absolute position {x} px {y} px",
        tool="swaymsg",
    )


def hypr_float_expression(address: str) -> str:
    """Build a Lua float-toggle expression targeting a validated window address."""
    if not HYPRLAND_ADDRESS.fullmatch(address):
        raise ToggleError(f"hyprland: invalid window address {address!r}")
    return f'hl.dispatch(hl.dsp.window.float({{action = "toggle", window = "address:{address}"}}))'


def backend_hyprland() -> None:
    """Toggle the active Hyprland window, using one Lua eval for centered resize."""
    window = run_json(["hyprctl", "activewindow", "-j"])
    if not isinstance(window, Mapping) or not window.get("address"):
        return
    monitors = run_json(["hyprctl", "monitors", "-j"])
    mon_ref = str(window.get("monitor", ""))
    monitor = next(
        (
            mon
            for mon in monitors
            if mon_ref and (str(mon.get("id")) == mon_ref or mon.get("name") == mon_ref)
        ),
        None,
    )
    if monitor is None and len(monitors) == 1:
        monitor = monitors[0]
    if monitor is None:
        raise ToggleError(f"hyprland: monitor {mon_ref!r} not found")

    identifiers = (
        window.get("class"),
        window.get("initialClass"),
        window.get("title"),
        window.get("initialTitle"),
    )
    if window.get("floating") is True or is_excluded(identifiers):
        run(["hyprctl", "eval", hypr_float_expression(str(window["address"]))])
        return

    width, height, x, y = float_geometry(monitor)
    lua = (
        "local w = hl.get_active_window(); "
        'hl.dispatch(hl.dsp.window.float({action = "toggle", window = w})); '
        f"hl.dispatch(hl.dsp.window.resize({{x = {width}, y = {height}, window = w}})); "
        f"hl.dispatch(hl.dsp.window.move({{x = {x}, y = {y}, window = w}}))"
    )
    run(["hyprctl", "eval", lua])


def backend_niri() -> None:
    """Toggle the focused niri window; move relative to the working area."""
    window = run_json(["niri", "msg", "--json", "focused-window"])
    if not isinstance(window, Mapping) or window.get("id") is None:
        return
    output = run_json(["niri", "msg", "--json", "focused-output"])
    if not isinstance(output, Mapping):
        raise ToggleError("niri: cannot determine focused output")

    logical = output.get("logical") if isinstance(output.get("logical"), Mapping) else {}
    ow = round(float(logical.get("width", output.get("width", 0))))
    oh = round(float(logical.get("height", output.get("height", 0))))
    if ow <= 0 or oh <= 0:
        raise ToggleError("niri: invalid focused output dimensions")

    win_id = str(window["id"])
    identifiers = (window.get("app_id"), window.get("title"), window.get("class"))
    if window.get("is_floating") is True or is_excluded(identifiers):
        run(["niri", "msg", "action", "toggle-window-floating", "--id", win_id])
        return

    width = round(FLOAT_SCALE * ow)
    height = round(FLOAT_SCALE * oh)
    x = (ow - width) // 2
    y = (oh - height) // 2 - TOP_RESERVE
    run(["niri", "msg", "action", "toggle-window-floating", "--id", win_id])
    run(["niri", "msg", "action", "set-window-width", str(width), "--id", win_id])
    run(["niri", "msg", "action", "set-window-height", str(height), "--id", win_id])
    run(
        [
            "niri",
            "msg",
            "action",
            "move-floating-window",
            "-x",
            str(x),
            "-y",
            str(y),
            "--id",
            win_id,
        ]
    )


BACKENDS = {
    "i3": backend_i3,
    "sway": backend_sway,
    "hyprland": backend_hyprland,
    "niri": backend_niri,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, pick a backend, and report errors on stderr."""
    parser = argparse.ArgumentParser(
        description="Toggle floating window with centered 75% geometry"
    )
    parser.add_argument(
        "wm", nargs="?", choices=tuple(BACKENDS), help="window manager (default: detect)"
    )
    args = parser.parse_args(argv)
    try:
        wm = args.wm or detect_wm()
        BACKENDS[wm]()
    except (
        ToggleError,
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        print(f"toggle-floating: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
