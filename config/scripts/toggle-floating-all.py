#!/usr/bin/env python3
"""Float all normal windows of the current workspace in a diagonal cascade."""

from __future__ import annotations

import contextlib
import sys
import time
from collections.abc import Mapping, Sequence
from typing import Any

import wm_floating as wf


def id_sort_key(value: Any) -> tuple[int, Any]:
    """Sort WM identifiers numerically when possible, else lexicographically."""
    try:
        return 0, int(str(value), 16) if str(value).startswith("0x") else int(value)
    except (TypeError, ValueError):
        return 1, str(value)


i3_workspace_state = wf.i3_workspace_state
i3_ws_windows = wf.i3_ws_windows
i3_output_rect = wf.i3_output_rect


def backend_i3(sway: bool = False) -> None:
    """Cascade all normal windows of the focused i3/sway workspace, or tile them back."""
    tool = "swaymsg" if sway else "i3-msg"
    tree = wf.run_json([tool, "-t", "get_tree"])
    ws, ancestors, focused = i3_workspace_state(tree, sway)
    if ws is None:
        return
    entries = [
        (wf.i3_window_id(node), node)
        for node in i3_ws_windows(ws, sway)
        if not node.get("fullscreen_mode") and not wf.is_excluded(wf.i3_identifiers(node, sway))
    ]
    if not entries:
        return
    active = wf.i3_window_id(focused) if focused is not None else None
    wm = "sway" if sway else "i3"
    ws_id = wf.float_layout_ws_id(ws)
    commands: list[str] = []
    saved_state = wf.read_float_layout_state(wm, ws_id)
    if any(node.get("floating") not in wf.FLOAT_ON for _, node in entries):
        ordered = sorted(entries, key=lambda pair: id_sort_key(pair[0]))
        if active is not None:
            ordered = [pair for pair in ordered if pair[0] != active] + [
                pair for pair in ordered if pair[0] == active
            ]
        output = i3_output_rect(ws, ancestors, sway)
        for (con_id, _), (width, height, x, y) in zip(
            ordered, wf.cascade_geometry(output, len(ordered))
        ):
            commands.append(
                f'[con_id="{con_id}"] floating enable, resize set {width} px {height} px, '
                f"move absolute position {x} px {y} px"
            )
        layout_info = wf.i3_tiled_layout_state(ws, sway)
        if layout_info is not None:
            layout, split = layout_info
            ids = [con_id for con_id, _ in ordered]
            wf.write_float_layout_state(wm, ws_id, layout, split, ids)
            saved_state = None
        committed = False
        try:
            if commands:
                wf.run_i3_command("; ".join(commands), tool=tool)
            committed = True
        finally:
            if not committed and layout_info is not None:
                wf.clear_float_layout_state(wm, ws_id)
        return
    for con_id, _ in entries:
        commands.append(f'[con_id="{con_id}"] floating disable')
    if active is not None:
        commands.append(f'[con_id="{active}"] focus')
    active_ids = wf.float_layout_ids(saved_state) if saved_state is not None else set()
    entry_ids = {str(con_id) for con_id, _ in entries}
    saved_layout = (
        saved_state.get("layout") if saved_state is not None and active_ids & entry_ids else None
    )
    if saved_layout in wf.FLOAT_LAYOUTS:
        commands.append(f"layout {saved_layout}")
    try:
        if commands:
            wf.run_i3_command("; ".join(commands), tool=tool)
    finally:
        if saved_state is not None:
            wf.clear_float_layout_state(wm, ws_id)


def hypr_eval(lua: str) -> None:
    """Run a Lua dispatch expression and surface Hyprland eval errors."""
    out = wf.run(["hyprctl", "eval", lua])
    if out.startswith("error:"):
        raise wf.ToggleError(f"hyprctl eval: {out}")


def hypr_target(address: Any) -> str:
    """Validate a Hyprland window address and return its Lua selector."""
    text = str(address)
    if not wf.HYPRLAND_ADDRESS.fullmatch(text):
        raise wf.ToggleError(f"hyprland: invalid window address {text!r}")
    return f"address:{text}"


def hypr_focus(address: str) -> None:
    """Keep the active window focused after dispatching geometry commands."""
    hypr_eval(f'hl.dispatch(hl.dsp.focus({{window = "{address}"}}))')


def backend_hyprland() -> None:
    """Cascade all normal windows of the active Hyprland workspace, or tile them back."""
    clients = wf.run_json(["hyprctl", "clients", "-j"])
    active_ws = wf.run_json(["hyprctl", "activeworkspace", "-j"])
    active_win = wf.run_json(["hyprctl", "activewindow", "-j"])
    ws_id = active_ws.get("id")
    entries = [
        client
        for client in clients
        if isinstance(client, Mapping)
        and isinstance(client.get("workspace"), Mapping)
        and client["workspace"].get("id") == ws_id
        and client["workspace"].get("type", "normal") == "normal"
        and not client.get("hidden")
        and not client.get("fullscreen")
        and not client.get("fullscreenClient")
        and not wf.is_excluded(
            (
                client.get("class"),
                client.get("initialClass"),
                client.get("title"),
                client.get("initialTitle"),
            )
        )
    ]
    if not entries:
        return
    active_addr = str(active_win.get("address") or "")
    ordered = sorted(entries, key=lambda client: id_sort_key(client["address"]))
    active_present = active_addr in {str(c["address"]) for c in ordered}
    if active_present:
        ordered = [c for c in ordered if str(c["address"]) != active_addr] + [
            c for c in ordered if str(c["address"]) == active_addr
        ]

    parts: list[str] = []
    if any(client.get("floating") is not True for client in ordered):
        monitors = wf.run_json(["hyprctl", "monitors", "-j"])
        active_mon = active_win.get("monitor") if active_present else ordered[0].get("monitor")
        monitor = next(
            (
                mon
                for mon in monitors
                if active_mon is not None
                and (str(mon.get("id")) == str(active_mon) or mon.get("name") == str(active_mon))
            ),
            None,
        )
        if monitor is None and len(monitors) == 1:
            monitor = monitors[0]
        if monitor is None:
            raise wf.ToggleError(f"hyprland: monitor {active_mon!r} not found")
        float_parts = [
            f"hl.dispatch(hl.dsp.window.float("
            f'{{action = "enable", window = "{hypr_target(c["address"])}"}}))'
            for c in ordered
        ]
        for client, (width, height, x, y) in zip(
            ordered, wf.cascade_geometry(monitor, len(ordered))
        ):
            target = hypr_target(client["address"])
            parts.append(
                f"hl.dispatch(hl.dsp.window.resize("
                f'{{x = {width}, y = {height}, window = "{target}"}}))'
            )
            parts.append(
                f'hl.dispatch(hl.dsp.window.move({{x = {x}, y = {y}, window = "{target}"}}))'
            )
        top_addr = active_addr if active_present else str(ordered[-1]["address"])
        if wf.HYPRLAND_ADDRESS.fullmatch(top_addr):
            parts.append(
                f"hl.dispatch(hl.dsp.window.alter_zorder("
                f'{{window = "address:{top_addr}", mode = "top"}}))'
            )
        # Float first: in the same eval a resize can land while the window is still
        # tiled (Hyprland 0.57.2: width 1441 instead of 1440).
        hypr_eval("; ".join(float_parts))
        hypr_eval("; ".join(parts))
        # The first floated window can retain 1 px of its tiled width; re-apply
        # exact geometry only where the live state drifted.
        live = {
            str(client["address"]): client
            for client in wf.run_json(["hyprctl", "clients", "-j"])
            if isinstance(client, Mapping) and client.get("address")
        }
        fixes = []
        for client, (width, height, x, y) in zip(
            ordered, wf.cascade_geometry(monitor, len(ordered))
        ):
            actual = live.get(str(client["address"]))
            if actual is not None and (
                actual.get("size") != [width, height] or actual.get("at") != [x, y]
            ):
                target = hypr_target(client["address"])
                fixes.append(
                    f"hl.dispatch(hl.dsp.window.resize("
                    f'{{x = {width}, y = {height}, window = "{target}"}})); '
                    f'hl.dispatch(hl.dsp.window.move({{x = {x}, y = {y}, window = "{target}"}}))'
                )
        if fixes:
            hypr_eval("; ".join(fixes))
    else:
        for client in ordered:
            target = hypr_target(client["address"])
            parts.append(
                f'hl.dispatch(hl.dsp.window.float({{action = "disable", window = "{target}"}}))'
            )
        hypr_eval("; ".join(parts))
    if wf.HYPRLAND_ADDRESS.fullmatch(active_addr):
        hypr_focus(f"address:{active_addr}")


def niri_live_floating(client: wf.NiriClient) -> dict[str, bool]:
    """Read the current is_floating state of all Niri windows from IPC."""
    windows = client.json("Windows")
    if not isinstance(windows, list):
        raise wf.ToggleError("niri: unexpected windows IPC response")
    return {
        str(win.get("id")): win.get("is_floating") is True
        for win in windows
        if isinstance(win, Mapping) and win.get("id") is not None
    }


def niri_wait_floating_state(
    client: wf.NiriClient, wanted: Mapping[str, bool], error: str, attempts: int = 6
) -> None:
    """Poll Niri IPC until every tracked window matches its wanted is_floating."""
    for _ in range(attempts):
        live = niri_live_floating(client)
        if all(live.get(win_id) == state for win_id, state in wanted.items()):
            return
        time.sleep(0.01)
    raise wf.ToggleError(error)


def niri_wait_floating(client: wf.NiriClient, ids: Sequence[str]) -> None:
    """Wait until every window is reported floating by niri IPC, else raise."""
    niri_wait_floating_state(
        client, {win_id: True for win_id in ids}, "niri: windows did not become floating"
    )


def niri_restore_floating(client: wf.NiriClient, initial: Mapping[str, bool]) -> list[str]:
    """Restore initial is_floating despite in-flight Niri actions.

    Re-read live state before each pass, dispatch inverse transitions only for
    drifted windows, then poll until settled. Up to 3 passes absorb pending
    actions that land after an earlier pass. Original geometry is not restored:
    Niri IPC does not expose the pre-cascade floating size/position to revert to.
    """
    errors: list[str] = []
    settled = False
    for _ in range(3):
        try:
            live = niri_live_floating(client)
        except wf.ToggleError as exc:
            errors.append(str(exc))
            break
        wanted = {win_id: state for win_id, state in initial.items() if win_id in live}
        batch = [
            wf.niri_action_float(win_id) if was_floating else wf.niri_action_tile(win_id)
            for win_id, was_floating in wanted.items()
            if live[win_id] != was_floating
        ]
        if batch:
            try:
                client.actions(batch)
            except wf.ToggleError as exc:
                errors.append(str(exc))
        try:
            niri_wait_floating_state(client, wanted, "niri: rollback did not settle")
        except wf.ToggleError:
            continue
        settled = True
        break
    if not settled:
        errors.append("niri: rollback did not settle")
    return list(dict.fromkeys(errors))


def niri_restore_focus(
    client: wf.NiriClient, ids: Sequence[str], active_id: str | None
) -> list[str]:
    """Re-raise windows bottom-to-top and leave the active window focused."""
    order = [win_id for win_id in ids if win_id != active_id]
    if active_id is not None:
        order.append(active_id)
    try:
        client.actions([wf.niri_action_focus(win_id) for win_id in order])
        return []
    except wf.ToggleError as exc:
        return [str(exc)]


def backend_niri() -> None:
    """Best-effort cascade of Niri windows, or tile them back, with rollback.

    Uses one persistent direct Unix IPC connection per click (CLI fallback only
    if no socket is available). Niri IPC 26.12 exposes is_floating but no
    fullscreen flag, so fullscreen windows cannot be reliably excluded. Initial
    is_floating is recorded per window; on failure, rollback settles
    floating/tiling state (including in-flight actions) and restores
    focus/z-order, then reports a non-zero error. Geometry of already-processed
    windows is not reverted (no original floating size/position via IPC);
    failures before the geometry phase leave tiled window widths unchanged.
    """
    with wf.NiriClient() as client:
        windows = client.json("Windows")
        workspaces = client.json("Workspaces")
        # Niri 26.12 Windows already carries is_focused; query FocusedWindow only for
        # older/stub responses that omit it (saves one process/round-trip per click).
        marked = [
            win for win in windows if isinstance(win, Mapping) and win.get("is_focused") is True
        ]
        focused = marked[0] if len(marked) == 1 else client.json("FocusedWindow")
        ws = next((entry for entry in workspaces if entry.get("is_focused") is True), None)
        if ws is None:
            raise wf.ToggleError("niri: cannot determine focused workspace")
        ws_id = ws.get("id")
        active_id = (
            str(focused["id"])
            if isinstance(focused, Mapping) and focused.get("id") is not None
            else None
        )
        entries = [
            win
            for win in windows
            if isinstance(win, Mapping)
            and win.get("workspace_id") == ws_id
            and not wf.is_excluded((win.get("app_id"), win.get("title"), win.get("class")))
        ]
        if not entries:
            return
        ordered = sorted(entries, key=lambda win: id_sort_key(win["id"]))
        if active_id in {str(win["id"]) for win in ordered}:
            ordered = [w for w in ordered if str(w["id"]) != active_id] + [
                w for w in ordered if str(w["id"]) == active_id
            ]
        ids = [str(win["id"]) for win in ordered]
        initial = {str(win["id"]): win.get("is_floating") is True for win in ordered}

        cascading = any(not floating for floating in initial.values())
        # Маркер на всё действие каскада (оба направления): вотчер буферизует
        # поток событий, не видя промежуточных состояний и не мешая z-order/фокусу.
        with wf.niri_cascade_marker() as phase:
            try:
                if cascading:
                    output = client.json("FocusedOutput")
                    if not isinstance(output, Mapping):
                        raise wf.ToggleError("niri: invalid focused output")
                    logical = (
                        output.get("logical") if isinstance(output.get("logical"), Mapping) else {}
                    )
                    ow = round(float(logical.get("width", output.get("width", 0))))
                    oh = round(float(logical.get("height", output.get("height", 0))))
                    if ow <= 0 or oh <= 0:
                        raise wf.ToggleError("niri: invalid focused output dimensions")
                    client.actions(
                        [
                            wf.niri_action_float(win_id)
                            for win_id, was_floating in initial.items()
                            if not was_floating
                        ]
                    )
                    niri_wait_floating(client, ids)
                    batch: list[tuple[dict[str, Any], list[str]]] = []
                    for win_id, (width, height, x, y) in zip(
                        ids, wf.cascade_geometry({"width": ow, "height": oh}, len(ids))
                    ):
                        batch.append(wf.niri_action_width_px(win_id, width))
                        batch.append(wf.niri_action_height_px(win_id, height))
                        batch.append(wf.niri_action_move_floating(win_id, x, y - wf.TOP_RESERVE))
                    # Niri raises floating windows by focus: focus bottom-to-top, active last.
                    batch.extend(
                        wf.niri_action_focus(win_id) for win_id in ids if win_id != active_id
                    )
                    if active_id is not None:
                        batch.append(wf.niri_action_focus(active_id))
                    client.actions(batch)
                    return

                # Fresh watcher state right before the action; watcher owns width normalization.
                state = wf.niri_watch_state()
                known_mode = wf.niri_ws_mode_known(state, ws_id)
                watcher_owns = known_mode is not None and wf.niri_watcher_alive()
                # Fallback counts all tiled columns on ws, including excluded/left-tiled
                # windows: niri gives 50% per column once ≥2 columns remain.
                id_set = set(ids)
                tiled_total = sum(
                    1
                    for win in windows
                    if isinstance(win, Mapping)
                    and win.get("workspace_id") == ws_id
                    and (win.get("is_floating") is not True or str(win.get("id")) in id_set)
                )
                target = (
                    None
                    if watcher_owns
                    else ("50%" if known_mode == "niri" and tiled_total >= 2 else "100%")
                )
                if target is None:
                    client.actions([wf.niri_action_tile(win_id) for win_id in ids])
                else:
                    batch = []
                    for win_id in ids:
                        batch.append(wf.niri_action_width_pct(win_id, target))
                        batch.append(wf.niri_action_tile(win_id))
                        batch.append(wf.niri_action_width_pct(win_id, target))
                    # Best-effort widths: a floating window may reject SetWindowWidth.
                    client.try_actions(batch)
                if target == "50%":
                    # Match toggle-floating.py viewport realignment after unfloating at fixed px.
                    focus_batch = [wf.niri_action_focus_column_first()]
                    if active_id is not None:
                        focus_batch.append(wf.niri_action_focus(active_id))
                    client.actions(focus_batch)
                elif watcher_owns and active_id is not None:
                    with contextlib.suppress(wf.ToggleError):
                        focused_now = client.json("FocusedWindow")
                        if (
                            not isinstance(focused_now, Mapping)
                            or str(focused_now.get("id")) != active_id
                        ):
                            client.actions([wf.niri_action_focus(active_id)])
            except wf.ToggleError as exc:
                # Ограниченное file-polling ожидание ack только на пути отката:
                # фаза каскада закрывается, буфер проигрывается, затем новая фаза undo.
                wf.niri_end_marker_phase(phase, wait=True)
                with wf.niri_cascade_marker():
                    errors = niri_restore_floating(client, initial)
                    errors.extend(niri_restore_focus(client, ids, active_id))
                if errors:
                    raise wf.ToggleError(
                        f"{exc}; rollback failed: {'; '.join(dict.fromkeys(errors))}"
                    ) from exc
                raise
            finally:
                wf.niri_end_marker_phase(phase)


BACKENDS = {
    "i3": lambda: backend_i3(sway=False),
    "sway": lambda: backend_i3(sway=True),
    "hyprland": backend_hyprland,
    "niri": backend_niri,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments, pick a backend, and report errors on stderr."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 1 or (args and args[0] not in BACKENDS):
        print("usage: toggle-floating-all.py [i3|sway|hyprland|niri]", file=sys.stderr)
        return 2
    try:
        wm = args[0] if args else wf.detect_wm()
        with wf.wm_lock(wm):
            BACKENDS[wm]()
    except (wf.ToggleError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"toggle-floating-all: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
