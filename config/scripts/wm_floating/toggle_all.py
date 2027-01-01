"""Float all normal windows of the current workspace in a diagonal cascade."""

from __future__ import annotations

import contextlib
import sys
import time
from collections.abc import Mapping, Sequence
from typing import Any

import wm_cascade.state as cs
from wm_floating import common as wfc
from wm_floating import i3 as wfi3
from wm_floating import niri_ipc as nipc
from wm_floating import niri_watch as nwatch


def id_sort_key(value: Any) -> tuple[int, Any]:
    """Sort WM identifiers numerically when possible, else lexicographically."""
    try:
        return 0, int(str(value), 16) if str(value).startswith("0x") else int(value)
    except (TypeError, ValueError):
        return 1, str(value)


i3_workspace_state = wfi3.i3_workspace_state
i3_ws_windows = wfi3.i3_ws_windows
i3_output_rect = wfi3.i3_output_rect


def backend_i3(sway: bool = False) -> None:
    """Cascade all normal windows of the focused i3/sway workspace, or tile them back."""
    tool = "swaymsg" if sway else "i3-msg"
    tree = wfc.run_json([tool, "-t", "get_tree"])
    ws, ancestors, focused = i3_workspace_state(tree, sway)
    if ws is None:
        return
    entries = [
        (wfi3.i3_window_id(node), node)
        for node in i3_ws_windows(ws, sway)
        if not node.get("fullscreen_mode") and not wfc.is_excluded(wfi3.i3_identifiers(node, sway))
    ]
    if not entries:
        return
    active = wfi3.i3_window_id(focused) if focused is not None else None
    wm = "sway" if sway else "i3"
    ws_id = cs.float_layout_ws_id(ws)
    commands: list[str] = []
    saved_state = cs.load_state(wm, ws_id)
    live_ids = {str(con_id) for con_id, _ in entries}
    cascading = not cs.is_active(wm, ws_id, live=live_ids) and any(
        node.get("floating") not in wfc.FLOAT_ON for _, node in entries
    )
    if cascading:
        ordered = sorted(entries, key=lambda pair: id_sort_key(pair[0]))
        if active is not None:
            ordered = [pair for pair in ordered if pair[0] != active] + [
                pair for pair in ordered if pair[0] == active
            ]
        output = i3_output_rect(ws, ancestors, sway)
        for (con_id, _), (width, height, x, y) in zip(
            ordered, wfc.cascade_geometry(output, len(ordered))
        ):
            commands.append(
                f'[con_id="{con_id}"] floating enable, resize set {width} px {height} px, '
                f"move absolute position {x} px {y} px"
            )
        layout_info = wfi3.i3_tiled_layout_state(ws, sway)
        if layout_info is not None:
            layout, split = layout_info
            ids = [con_id for con_id, _ in ordered]
            cs.clear_float_layout_state(wm, ws_id)
            cs.write_float_layout_state(
                wm,
                ws_id,
                layout,
                split,
                ids,
                version=cs.VERSION,
                session=cs.session_fingerprint(wm) or None,
            )
            saved_state = None
        committed = False
        try:
            if commands:
                wfc.run_i3_command("; ".join(commands), tool=tool)
            committed = True
        finally:
            if not committed and layout_info is not None:
                cs.clear_float_layout_state(wm, ws_id)
        return
    for con_id, _ in entries:
        commands.append(f'[con_id="{con_id}"] floating disable')
    if active is not None:
        commands.append(f'[con_id="{active}"] focus')
    active_ids = cs.float_layout_ids(saved_state) if saved_state is not None else set()
    entry_ids = {str(con_id) for con_id, _ in entries}
    saved_layout = (
        saved_state.get("layout") if saved_state is not None and active_ids & entry_ids else None
    )
    if saved_layout in wfc.FLOAT_LAYOUTS:
        commands.append(f"layout {saved_layout}")
    try:
        if commands:
            wfc.run_i3_command("; ".join(commands), tool=tool)
    finally:
        if saved_state is not None:
            cs.clear_float_layout_state(wm, ws_id)


def hypr_eval(lua: str) -> None:
    """Run a Lua dispatch expression and surface Hyprland eval errors."""
    out = wfc.run(["hyprctl", "eval", lua])
    if out.startswith("error:"):
        raise wfc.ToggleError(f"hyprctl eval: {out}")


def hypr_lua_quote(text: str) -> str:
    """Quote any string as a single-line Lua literal (no raw control bytes)."""
    out = ['"']
    for ch in text:
        if ch in ('"', "\\"):
            out.append("\\" + ch)
        elif ch.isprintable():
            out.append(ch)
        else:
            out.extend(f"\\{byte:03d}" for byte in ch.encode("utf-8"))
    out.append('"')
    return "".join(out)


def hypr_cascade_set_ws(state: Mapping[str, Any]) -> None:
    """Publish committed cascade ids to the Lua pre-map hook."""
    g = "_G.hypr_cascade"
    token = hypr_lua_quote(str(state["session"]))
    ws = hypr_lua_quote(str(state["ws_id"]))
    entries = ", ".join(f"[{hypr_lua_quote(str(i))}] = true" for i in state["ids"])
    hypr_eval(
        f'{g} = (type({g}) == "table" and {g}.session == {token}) and {g} '
        f"or {{ session = {token}, ids = {{}} }}; "
        f'{g}.ids = type({g}.ids) == "table" and {g}.ids or {{}}; '
        f"{g}.ids[{ws}] = {{{entries}}}"
    )


def hypr_cascade_clear_ws(ws: Any) -> None:
    """Remove one workspace's cascade ids from the Lua pre-map hook."""
    key = cs.ws_key(ws)
    if not key:
        return
    g = "_G.hypr_cascade"
    with contextlib.suppress(wfc.ToggleError):
        hypr_eval(
            f'if type({g}) == "table" and type({g}.ids) == "table" then '
            f"{g}.ids[{hypr_lua_quote(key)}] = nil end"
        )


def hypr_target(address: Any) -> str:
    """Validate a Hyprland window address and return its Lua selector."""
    text = str(address)
    if not wfc.HYPRLAND_ADDRESS.fullmatch(text):
        raise wfc.ToggleError(f"hyprland: invalid window address {text!r}")
    return f"address:{text}"


def hypr_focus(address: str) -> None:
    """Keep the active window focused after dispatching geometry commands."""
    hypr_eval(f'hl.dispatch(hl.dsp.focus({{window = "{address}"}}))')


def backend_hyprland() -> None:
    """Cascade all normal windows of the active Hyprland workspace, or tile them back."""
    clients = wfc.run_json(["hyprctl", "clients", "-j"])
    active_ws = wfc.run_json(["hyprctl", "activeworkspace", "-j"])
    active_win = wfc.run_json(["hyprctl", "activewindow", "-j"])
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
        and not wfc.is_excluded(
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

    ids = [str(client["address"]) for client in ordered]
    active_state = cs.is_active("hyprland", ws_id, live=ids)
    cascading = not active_state and any(client.get("floating") is not True for client in ordered)
    if cascading:
        committed_state = cs.commit("hyprland", ws_id, ids)
    committed = False
    try:
        parts: list[str] = []
        if cascading:
            monitors = wfc.run_json(["hyprctl", "monitors", "-j"])
            active_mon = active_win.get("monitor") if active_present else ordered[0].get("monitor")
            monitor = next(
                (
                    mon
                    for mon in monitors
                    if active_mon is not None
                    and (
                        str(mon.get("id")) == str(active_mon) or mon.get("name") == str(active_mon)
                    )
                ),
                None,
            )
            if monitor is None and len(monitors) == 1:
                monitor = monitors[0]
            if monitor is None:
                raise wfc.ToggleError(f"hyprland: monitor {active_mon!r} not found")
            float_parts = [
                f"hl.dispatch(hl.dsp.window.float("
                f'{{action = "enable", window = "{hypr_target(c["address"])}"}}))'
                for c in ordered
            ]
            for client, (width, height, x, y) in zip(
                ordered, wfc.cascade_geometry(monitor, len(ordered))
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
            if wfc.HYPRLAND_ADDRESS.fullmatch(top_addr):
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
                for client in wfc.run_json(["hyprctl", "clients", "-j"])
                if isinstance(client, Mapping) and client.get("address")
            }
            fixes = []
            for client, (width, height, x, y) in zip(
                ordered, wfc.cascade_geometry(monitor, len(ordered))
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
            hypr_cascade_set_ws(committed_state)
        else:
            for client in ordered:
                target = hypr_target(client["address"])
                parts.append(
                    f'hl.dispatch(hl.dsp.window.float({{action = "disable", window = "{target}"}}))'
                )
            hypr_eval("; ".join(parts))
        if wfc.HYPRLAND_ADDRESS.fullmatch(active_addr):
            hypr_focus(f"address:{active_addr}")
        committed = True
    finally:
        if not committed or not cascading:
            try:
                cs.clear("hyprland", ws_id)
            finally:
                hypr_cascade_clear_ws(ws_id)


def niri_live_floating(client: nipc.NiriClient) -> dict[str, bool]:
    """Read the current is_floating state of all Niri windows from IPC."""
    windows = client.json("Windows")
    if not isinstance(windows, list):
        raise wfc.ToggleError("niri: unexpected windows IPC response")
    return {
        str(win.get("id")): win.get("is_floating") is True
        for win in windows
        if isinstance(win, Mapping) and win.get("id") is not None
    }


def niri_wait_floating_state(
    client: nipc.NiriClient, wanted: Mapping[str, bool], error: str, attempts: int = 6
) -> None:
    """Poll Niri IPC until every tracked window matches its wanted is_floating."""
    for _ in range(attempts):
        live = niri_live_floating(client)
        if all(live.get(win_id) == state for win_id, state in wanted.items()):
            return
        time.sleep(0.01)
    raise wfc.ToggleError(error)


def niri_wait_floating(client: nipc.NiriClient, ids: Sequence[str]) -> None:
    """Wait until every window is reported floating by niri IPC, else raise."""
    niri_wait_floating_state(
        client, {win_id: True for win_id in ids}, "niri: windows did not become floating"
    )


def niri_restore_floating(client: nipc.NiriClient, initial: Mapping[str, bool]) -> list[str]:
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
        except wfc.ToggleError as exc:
            errors.append(str(exc))
            break
        wanted = {win_id: state for win_id, state in initial.items() if win_id in live}
        batch = [
            nipc.niri_action_float(win_id) if was_floating else nipc.niri_action_tile(win_id)
            for win_id, was_floating in wanted.items()
            if live[win_id] != was_floating
        ]
        if batch:
            try:
                client.actions(batch)
            except wfc.ToggleError as exc:
                errors.append(str(exc))
        try:
            niri_wait_floating_state(client, wanted, "niri: rollback did not settle")
        except wfc.ToggleError:
            continue
        settled = True
        break
    if not settled:
        errors.append("niri: rollback did not settle")
    return list(dict.fromkeys(errors))


def niri_restore_focus(
    client: nipc.NiriClient, ids: Sequence[str], active_id: str | None
) -> list[str]:
    """Re-raise windows bottom-to-top and leave the active window focused."""
    order = [win_id for win_id in ids if win_id != active_id]
    if active_id is not None:
        order.append(active_id)
    try:
        client.actions([nipc.niri_action_focus(win_id) for win_id in order])
        return []
    except wfc.ToggleError as exc:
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
    with nipc.NiriClient() as client:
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
            raise wfc.ToggleError("niri: cannot determine focused workspace")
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
            and not wfc.is_excluded((win.get("app_id"), win.get("title"), win.get("class")))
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

        cascading = not cs.is_active("niri", ws_id, live=ids) and any(
            not floating for floating in initial.values()
        )
        # Маркер на всё действие каскада (оба направления): вотчер буферизует
        # поток событий, не видя промежуточных состояний и не мешая z-order/фокусу.
        with nwatch.niri_cascade_marker() as phase:
            committed = False
            try:
                if cascading:
                    cs.commit("niri", ws_id, ids)
                    output = client.json("FocusedOutput")
                    if not isinstance(output, Mapping):
                        raise wfc.ToggleError("niri: invalid focused output")
                    logical = (
                        output.get("logical") if isinstance(output.get("logical"), Mapping) else {}
                    )
                    ow = round(float(logical.get("width", output.get("width", 0))))
                    oh = round(float(logical.get("height", output.get("height", 0))))
                    if ow <= 0 or oh <= 0:
                        raise wfc.ToggleError("niri: invalid focused output dimensions")
                    client.actions(
                        [
                            nipc.niri_action_float(win_id)
                            for win_id, was_floating in initial.items()
                            if not was_floating
                        ]
                    )
                    niri_wait_floating(client, ids)
                    batch: list[tuple[dict[str, Any], list[str]]] = []
                    for win_id, (width, height, x, y) in zip(
                        ids, wfc.cascade_geometry({"width": ow, "height": oh}, len(ids))
                    ):
                        batch.append(nipc.niri_action_width_px(win_id, width))
                        batch.append(nipc.niri_action_height_px(win_id, height))
                        batch.append(nipc.niri_action_move_floating(win_id, x, y - wfc.TOP_RESERVE))
                    # Niri raises floating windows by focus: focus bottom-to-top, active last.
                    batch.extend(
                        nipc.niri_action_focus(win_id) for win_id in ids if win_id != active_id
                    )
                    if active_id is not None:
                        batch.append(nipc.niri_action_focus(active_id))
                    client.actions(batch)
                    committed = True
                    return

                # Fresh watcher state right before the action; watcher owns width normalization.
                state = nwatch.niri_watch_state()
                known_mode = nwatch.niri_ws_mode_known(state, ws_id)
                watcher_owns = known_mode is not None and nwatch.niri_watcher_alive()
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
                    client.actions([nipc.niri_action_tile(win_id) for win_id in ids])
                else:
                    batch = []
                    for win_id in ids:
                        batch.append(nipc.niri_action_width_pct(win_id, target))
                        batch.append(nipc.niri_action_tile(win_id))
                        batch.append(nipc.niri_action_width_pct(win_id, target))
                    # Best-effort widths: a floating window may reject SetWindowWidth.
                    client.try_actions(batch)
                if target == "50%":
                    # Match toggle_active viewport realignment after unfloating at fixed px.
                    focus_batch = [nipc.niri_action_focus_column_first()]
                    if active_id is not None:
                        focus_batch.append(nipc.niri_action_focus(active_id))
                    client.actions(focus_batch)
                elif watcher_owns and active_id is not None:
                    with contextlib.suppress(wfc.ToggleError):
                        focused_now = client.json("FocusedWindow")
                        if (
                            not isinstance(focused_now, Mapping)
                            or str(focused_now.get("id")) != active_id
                        ):
                            client.actions([nipc.niri_action_focus(active_id)])
                committed = True
            except wfc.ToggleError as exc:
                # Ограниченное file-polling ожидание ack только на пути отката:
                # фаза каскада закрывается, буфер проигрывается, затем новая фаза undo.
                nwatch.niri_end_marker_phase(phase, wait=True)
                with nwatch.niri_cascade_marker():
                    errors = niri_restore_floating(client, initial)
                    errors.extend(niri_restore_focus(client, ids, active_id))
                if errors:
                    raise wfc.ToggleError(
                        f"{exc}; rollback failed: {'; '.join(dict.fromkeys(errors))}"
                    ) from exc
                raise
            finally:
                if not committed or not cascading:
                    cs.clear("niri", ws_id)
                nwatch.niri_end_marker_phase(phase)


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
        print("usage: wm-floating.sh toggle-all [i3|sway|hyprland|niri]", file=sys.stderr)
        return 2
    try:
        wm = args[0] if args else wfc.detect_wm()
        with wfc.wm_lock(wm):
            BACKENDS[wm]()
    except (wfc.ToggleError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"toggle-floating-all: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
