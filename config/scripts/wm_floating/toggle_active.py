"""Toggle a focused window to/from floating with centered 75% full-output geometry."""

from __future__ import annotations

import argparse
import contextlib
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence

from wm_floating.common import (
    FLOAT_ON,
    FLOAT_SCALE,
    HYPRLAND_ADDRESS,
    TOP_RESERVE,
    ToggleError,
    detect_wm,
    float_geometry,
    is_excluded,
    run,
    run_i3_command,
    run_json,
    wm_lock,
)
from wm_floating.i3 import (
    find_i3_focused,
    i3_identifiers,
    i3_window_id,
)
from wm_floating.niri_watch import (
    niri_tiled_width_target,
    niri_watch_state,
)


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

    identifiers = i3_identifiers(node)
    floating = node.get("floating") in FLOAT_ON
    target = f'[con_id="{i3_window_id(node)}"]'

    if floating or is_excluded(identifiers):
        run_i3_command(f"{target} floating toggle")
        return

    width, height, x, y = float_geometry(output)
    run_i3_command(
        f"{target} floating toggle, "
        f"resize set {width} px {height} px, "
        f"move absolute position {x} px {y} px"
    )


def backend_sway() -> None:
    """Toggle the focused sway view using full logical output dimensions."""
    tree = run_json(["swaymsg", "-t", "get_tree"])
    hit = find_i3_focused(tree, sway=True)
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

    identifiers = i3_identifiers(node, sway=True)
    floating = node.get("floating") in FLOAT_ON
    target = f'[con_id="{i3_window_id(node)}"]'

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


def niri_realign_viewport(win_id: str, ws: int | None) -> None:
    """Re-align viewport after unfloat if the unfloated window still holds focus."""
    try:
        focused = run_json(["niri", "msg", "--json", "focused-window"])
    except ToggleError:
        return
    if not isinstance(focused, Mapping) or str(focused.get("id")) != win_id:
        return
    if ws is not None and focused.get("workspace_id") != ws:
        return
    with contextlib.suppress(ToggleError):
        run(["niri", "msg", "action", "focus-column-first"])
        run(["niri", "msg", "action", "focus-window", "--id", win_id])


def niri_is_floating(win_id: str) -> bool:
    """Confirm a toggled niri window is actually floating before applying fixed geometry."""
    try:
        for _ in range(6):
            windows = run_json(["niri", "msg", "--json", "windows"])
            if not isinstance(windows, list):
                return False
            win = next(
                (
                    entry
                    for entry in windows
                    if isinstance(entry, Mapping) and str(entry.get("id")) == win_id
                ),
                None,
            )
            if win is not None and win.get("is_floating") is True:
                return True
            time.sleep(0.05)
    except ToggleError:
        return False
    return False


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
        raw_ws = window.get("workspace_id")
        ws = raw_ws if isinstance(raw_ws, int) and not isinstance(raw_ws, bool) else None
        state = niri_watch_state()
        try:
            windows = run_json(["niri", "msg", "--json", "windows"])
        except ToggleError:
            windows = []
        if not isinstance(windows, list):
            windows = []
        # Pre-set the floating width to the expected tiled target so Niri unfloats
        # directly into the right proportion before the watcher sees the window.
        target = niri_tiled_width_target(windows, win_id, ws, state)
        with contextlib.suppress(ToggleError):
            run(["niri", "msg", "action", "set-window-width", target, "--id", win_id])
        run(["niri", "msg", "action", "toggle-window-floating", "--id", win_id])
        # Niri unfloats into Fixed(px) from the floating width; re-applying the
        # percentage while tiled converts it to a Proportion so columns match
        # exactly (955 instead of 960) and do not overflow the output.
        with contextlib.suppress(ToggleError):
            run(["niri", "msg", "action", "set-window-width", target, "--id", win_id])
        if target == "50%":
            # Unfloating at 960px can leave a few px of viewport scroll even after
            # the width becomes 955px; re-align only if focus stayed on this window.
            niri_realign_viewport(win_id, ws)
        return

    width = round(FLOAT_SCALE * ow)
    height = round(FLOAT_SCALE * oh)
    x = (ow - width) // 2
    y = (oh - height) // 2 - TOP_RESERVE
    run(["niri", "msg", "action", "toggle-window-floating", "--id", win_id])
    # niri applies actions asynchronously; never set fixed px geometry on a tiled column
    # if the window was toggled back to tiled by another actor.
    if not niri_is_floating(win_id):
        return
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
        prog="wm-floating.sh toggle-active",
        description="Toggle floating window with centered 75% geometry",
    )
    parser.add_argument(
        "wm", nargs="?", choices=tuple(BACKENDS), help="window manager (default: detect)"
    )
    args = parser.parse_args(argv)
    try:
        wm = args.wm or detect_wm()
        # All backends read state then act; the lock makes that sequence atomic across
        # concurrent keypresses/bar clicks. i3/sway/hyprland send their commands in one
        # IPC/eval call targeting a specific window, so no extra post-toggle check is
        # needed there; niri issues separate actions and needs the floating re-check.
        with wm_lock(wm):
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
