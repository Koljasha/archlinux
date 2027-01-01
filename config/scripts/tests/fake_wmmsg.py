#!/usr/bin/env python3
"""Stateful fake swaymsg/i3-msg CLI for offline floating-layout tests."""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any


def _load(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _save(path: str, data: dict[str, Any]) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    os.replace(tmp, path)


def _find_node(root: dict[str, Any], con_id: Any) -> dict[str, Any] | None:
    chain = _find_chain(root, con_id)
    return chain[-1] if chain is not None else None


def _apply_commit_resets(state: dict[str, Any]) -> None:
    """Model Sway's first-commit reset of floating size after window::new.

    The moved position survives; the size reverts to the client's natural size
    once (on the first get_tree after ``floating enable``).
    """
    pending = state.get("pending_commits") or []
    if not pending:
        return
    for con_id in pending:
        node = _find_node(state["tree"], con_id)
        if node is None:
            continue
        natural = node.get("natural_rect") or {"width": 800, "height": 600}
        rect = node.setdefault("rect", {"x": 0, "y": 0, "width": 800, "height": 600})
        rect["width"] = natural["width"]
        rect["height"] = natural["height"]
    state["pending_commits"] = []


def _walk(node: dict[str, Any]):
    yield node
    for key in ("nodes", "floating_nodes"):
        for child in node.get(key) or []:
            yield from _walk(child)


def _find_chain(root: dict[str, Any], con_id: Any, ancestors: list[dict[str, Any]] | None = None):
    chain = ancestors if ancestors is not None else []
    here = [*chain, root]
    if root.get("id") == con_id:
        return here
    for key in ("nodes", "floating_nodes"):
        for child in root.get(key) or []:
            hit = _find_chain(child, con_id, here)
            if hit is not None:
                return hit
    return None


def _workspace_of(root: dict[str, Any], con_id: Any):
    chain = _find_chain(root, con_id)
    if chain is None:
        return None
    return next((item for item in reversed(chain) if item.get("type") == "workspace"), None)


def _parent_of(root: dict[str, Any], con_id: Any):
    chain = _find_chain(root, con_id)
    return chain[-2] if chain is not None and len(chain) >= 2 else None


def _remove(root: dict[str, Any], con_id: Any) -> dict[str, Any] | None:
    for key in ("nodes", "floating_nodes"):
        children = root.get(key) or []
        for idx, child in enumerate(children):
            if child.get("id") == con_id:
                return children.pop(idx)
            hit = _remove(child, con_id)
            if hit is not None:
                if (
                    key == "nodes"
                    and child.get("type") == "con"
                    and not child.get("nodes")
                    and not child.get("floating_nodes")
                ):
                    children.remove(child)
                return hit
    return None


def _toggle_layout(current: str) -> str:
    """Model `layout toggle split tabbed` / `layout toggle tabbed split`."""
    return "splith" if current in ("tabbed", "stacked") else "tabbed"


def _apply(tool: str, command: str, state: dict[str, Any]) -> tuple[bool, str]:
    criteria = re.match(r'\[con_id=(?:"([^"]+)"|([^\]]+))\]\s*(.*)', command)
    if criteria is not None:
        raw_id = criteria.group(1) or criteria.group(2)
        con_id: Any = int(raw_id) if raw_id is not None and raw_id.isdigit() else raw_id
        body = criteria.group(3)
    else:
        con_id, body = None, command
    fail = os.environ.get("FAKE_WM_FAIL", "")
    if fail and fail in command:
        return False, "fake command failure"
    for part in body.split(","):
        part = part.strip()
        if not part:
            continue
        ok, error = _apply_body(tool, part, con_id, state)
        if not ok:
            return ok, error
    return True, ""


def _apply_body(tool: str, body: str, con_id: Any, state: dict[str, Any]) -> tuple[bool, str]:
    root = state["tree"]
    if body.strip() == "focus next" and tool == "swaymsg":
        return True, ""

    if "floating enable" in body and con_id is not None:
        node = _remove(root, con_id)
        if node is None:
            return False, "no such con_id"
        ws = _workspace_of(root, con_id) or next(
            item
            for item in _walk(root)
            if item.get("type") == "workspace" and not str(item.get("name", "")).startswith("__")
        )
        node["floating"] = "user_on"
        if tool == "swaymsg":
            node["type"] = "floating_con"
            node.setdefault("natural_rect", {"width": 800, "height": 600})
            if state.get("sway_commit_reset"):
                state.setdefault("pending_commits", []).append(con_id)
        ws.setdefault("floating_nodes", []).append(node)
        return True, ""

    if "floating disable" in body and con_id is not None:
        node = _remove(root, con_id)
        if node is None:
            return False, "no such con_id"
        ws = _workspace_of(root, con_id) or next(
            item
            for item in _walk(root)
            if item.get("type") == "workspace" and not str(item.get("name", "")).startswith("__")
        )
        node["floating"] = "auto_off"
        if tool == "swaymsg":
            node["type"] = "con"
        found: dict[str, Any] | None = next(
            (
                child
                for child in ws.get("nodes") or []
                if child.get("layout") in ("tabbed", "stacked", "splith", "splitv")
            ),
            None,
        )
        container: dict[str, Any] = (
            found
            if found is not None
            else {
                "type": "con",
                "id": state.get("next_id", 100),
                "layout": "splith",
                "floating": "auto_off",
                "nodes": [],
            }
        )
        if found is None:
            state["next_id"] = container["id"] + 1
            ws.setdefault("nodes", []).append(container)
        container.setdefault("nodes", []).append(node)
        return True, ""

    if body.strip() == "focus" and con_id is not None:
        chain = _find_chain(root, con_id)
        if chain is None:
            return False, "no such con_id"
        for item in _walk(root):
            item["focused"] = False
        for item in chain:
            item["focused"] = True
        # Sway raises a floating container when focused via [con_id=...] focus.
        if tool == "swaymsg" and len(chain) >= 2 and chain[-2].get("type") == "workspace":
            parent = chain[-2]
            floating = parent.get("floating_nodes") or []
            if chain[-1] in floating:
                floating.remove(chain[-1])
                floating.append(chain[-1])
        return True, ""

    if body.startswith("layout "):
        if con_id is not None:
            subject = next((item for item in _walk(root) if item.get("id") == con_id), None)
        else:
            subject = next(
                (
                    item
                    for item in _walk(root)
                    if item.get("focused") is True
                    and (item.get("window") is not None or item.get("app_id") is not None)
                ),
                None,
            )
            if subject is None:
                subject = next((item for item in _walk(root) if item.get("focused") is True), None)
        if subject is None:
            return False, "no such con_id" if con_id is not None else "no focused window"
        parent = _parent_of(root, subject["id"])
        if subject.get("floating") in ("user_on", "auto_on") or parent is None:
            return False, "Unable to change layout of floating windows"
        current = str(parent.get("layout") or "splith")
        if body == "layout toggle split tabbed" or body == "layout toggle tabbed split":
            new_layout = _toggle_layout(current)
        else:
            match_layout = re.fullmatch(r"layout (tabbed|stacked|splith|splitv)", body)
            if match_layout is None:
                return False, f"unsupported layout command: {body}"
            new_layout = match_layout.group(1)
        parent["layout"] = new_layout
        return True, ""

    match_opacity = re.fullmatch(r"opacity (0(?:\.\d+)?|1(?:\.0+)?)", body)
    if match_opacity and con_id is not None:
        node = _find_node(root, con_id)
        if node is not None:
            node["opacity"] = float(match_opacity[1])
        return True, ""
    match_resize = re.fullmatch(r"resize set (\d+) px (\d+) px", body)
    match_move = re.fullmatch(r"move absolute position (-?\d+) px (-?\d+) px", body)
    if (match_resize or match_move) and con_id is not None:
        node = _find_node(root, con_id)
        if node is not None:
            rect = node.setdefault("rect", {"x": 0, "y": 0, "width": 800, "height": 600})
            if match_resize:
                rect["width"], rect["height"] = int(match_resize[1]), int(match_resize[2])
            else:
                assert match_move is not None
                rect["x"], rect["y"] = int(match_move[1]), int(match_move[2])
        return True, ""
    if body.startswith(("resize ", "move ")):
        return True, ""
    return False, f"unsupported command: {body}"


def main(argv: list[str]) -> int:
    tool, state_path = argv[1], argv[2]
    args = argv[3:]
    state = _load(state_path)
    if args[:2] == ["-t", "get_tree"]:
        _apply_commit_resets(state)
        _save(state_path, state)
        print(json.dumps(state["tree"]))
        return 0
    if args[:2] == ["-t", "get_outputs"]:
        print(json.dumps(state.get("outputs", [])))
        return 0
    if args[:2] == ["-t", "command"]:
        args = args[2:]
    command = " ".join(args)
    state.setdefault("log", []).append([tool, command])
    results = []
    for part in command.split(";"):
        part = part.strip()
        if not part:
            continue
        ok, error = _apply(tool, part, state)
        results.append({"success": ok} if ok else {"success": False, "error": error})
    _save(state_path, state)
    print(json.dumps(results if tool == "swaymsg" else results[-1]))
    return 2 if tool == "swaymsg" and any(not r["success"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
