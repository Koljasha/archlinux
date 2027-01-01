"""i3/sway tree, window, workspace, output and layout helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .common import (
    FLOAT_LAYOUTS,
    FLOAT_ON,
    FLOAT_SPLITS,
    SWAY_WINDOW_TYPES,
    ToggleError,
    is_excluded,
    run_json,
)


def is_i3_window(node: Mapping[str, Any], sway: bool = False) -> bool:
    """Check whether an i3/sway tree node represents a managed client."""
    if not sway:
        return node.get("window") is not None
    return node.get("type") in SWAY_WINDOW_TYPES and (
        node.get("window") is not None
        or node.get("app_id") is not None
        or bool(node.get("window_properties"))
    )


def i3_window_id(node: Mapping[str, Any]) -> int | str:
    """Return the con_id used in i3/sway criteria for a tree node."""
    return node.get("con_id") or node["id"]


def i3_identifiers(node: Mapping[str, Any], sway: bool = False) -> tuple[Any, ...]:
    """Collect class/instance/title identifiers for exclusion filtering."""
    props = node.get("window_properties") or {}
    if sway:
        return (
            node.get("app_id"),
            props.get("class"),
            props.get("instance"),
            props.get("title"),
            node.get("name"),
        )
    return (props.get("class"), props.get("instance"), props.get("title"), node.get("name"))


def find_i3_focused(
    tree: Mapping[str, Any], sway: bool = False
) -> tuple[Mapping[str, Any], list[Mapping[str, Any]]] | None:
    """Find the deepest focused window node and its ancestor chain."""
    matches: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if node.get("focused") is True and is_i3_window(node, sway):
            matches.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(tree, [])
    return matches[-1] if matches else None


def i3_workspace_state(
    tree: Mapping[str, Any], sway: bool = False
) -> tuple[Mapping[str, Any] | None, list[Mapping[str, Any]], Mapping[str, Any] | None]:
    """Return (focused workspace, ancestors, focused window node) from an i3/sway tree."""
    hit = find_i3_focused(tree, sway)
    if hit is None:
        return None, [], None
    node, ancestors = hit
    ws = next(
        (
            anc
            for anc in reversed(ancestors)
            if anc.get("type") == "workspace" and not str(anc.get("name", "")).startswith("__")
        ),
        None,
    )
    return ws, ancestors, node


def i3_ws_windows(ws: Mapping[str, Any], sway: bool = False) -> list[Mapping[str, Any]]:
    """Return window nodes of a workspace in tree order (tiled, then floating)."""
    found: list[Mapping[str, Any]] = []

    def walk(node: Mapping[str, Any]) -> None:
        if is_i3_window(node, sway):
            found.append(node)
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child)

    for key in ("nodes", "floating_nodes"):
        for child in ws.get(key) or []:
            walk(child)
    return found


def i3_output_rect(
    ws: Mapping[str, Any], ancestors: Sequence[Mapping[str, Any]], sway: bool = False
) -> Mapping[str, Any]:
    """Find the full output rect for the focused i3/sway workspace."""
    if sway:
        output_name = ws.get("output")
        outputs = run_json(["swaymsg", "-t", "get_outputs"])
        output = next((out for out in outputs if out.get("name") == output_name), None)
        if output is not None:
            return output
    output = next(
        (
            anc
            for anc in reversed(ancestors)
            if anc.get("type") == "output" and (anc.get("rect") or {}).get("width", 0) > 0
        ),
        None,
    )
    if output is None:
        raise ToggleError(f"{'sway' if sway else 'i3'}: cannot determine focused output")
    return output


def i3_layout_state(ancestors: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    """Return (nearest tiling layout, split orientation) from ancestors only.

    In i3, leaf window nodes carry a meaningless `layout: "splith"`, so including
    the leaf would mask the real tabbed/stacked container or workspace layout.
    """
    layout = next(
        (str(anc["layout"]) for anc in reversed(ancestors) if anc.get("layout") in FLOAT_LAYOUTS),
        None,
    )
    split = next(
        (str(anc["layout"]) for anc in reversed(ancestors) if anc.get("layout") in FLOAT_SPLITS),
        None,
    )
    return layout or split or "splith", split or "splith"


def i3_tiled_layout_state(ws: Mapping[str, Any], sway: bool = False) -> tuple[str, str] | None:
    """Detect layout/orientation from the focused (else first) participating tiled window.

    Excluded and fullscreen windows never decide the layout; the split orientation
    is taken from that window's own ancestor chain, never from sibling containers.
    """
    participants: list[tuple[Mapping[str, Any], list[Mapping[str, Any]]]] = []

    def walk(node: Mapping[str, Any], ancestors: list[Mapping[str, Any]]) -> None:
        if (
            is_i3_window(node, sway)
            and node.get("floating") not in FLOAT_ON
            and not node.get("fullscreen_mode")
            and not is_excluded(i3_identifiers(node, sway))
        ):
            participants.append((node, ancestors))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, [*ancestors, node])

    walk(ws, [])
    if not participants:
        return None
    focused = next(
        ((node, ancestors) for node, ancestors in participants if node.get("focused") is True),
        participants[0],
    )
    return i3_layout_state(focused[1])
