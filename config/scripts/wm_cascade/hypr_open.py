"""Maintain Hyprland's Lua cascade table and append new windows to durable state.

Modes (called by ~/.config/hypr/apps.lua):
  --append-only <address> <ws>  after inline `window.open` geometry dispatch
  --sync                        on `config.reloaded` (rebuild Lua table)

Durable state remains authoritative for the second cascade click; Lua never
reads files or calls hyprctl before mapping a window. All state is validated
strictly here (schema, session, types, unique ids) before syncing to `_G`.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any

import wm_cascade.state as cs
import wm_floating.common as wf

GLOBAL = "_G.hypr_cascade"
_ID_RE = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_WS_RE = re.compile(r"[a-zA-Z0-9_-]+")
_SYNC_PREFIX = f"{cs.CASCADE_PREFIX}hyprland-"


def hypr_eval(lua: str) -> None:
    """Run a Lua expression in Hyprland's VM and surface eval errors."""
    out = wf.run(["hyprctl", "eval", lua])
    if out.startswith("error:"):
        raise wf.ToggleError(f"hyprctl eval: {out}")


def lua_quote(text: str) -> str:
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


def lua_set_ws(session: str, ws_id: str, ids: Sequence[str]) -> str:
    """Lua expression setting one workspace's validated cascade ids."""
    entries = ", ".join(f"[{lua_quote(str(i))}] = true" for i in ids)
    token = lua_quote(session)
    ws = lua_quote(ws_id)
    return (
        f'{GLOBAL} = (type({GLOBAL}) == "table" and {GLOBAL}.session == {token}) '
        f"and {GLOBAL} or {{ session = {token}, ids = {{}} }}; "
        f'{GLOBAL}.ids = type({GLOBAL}.ids) == "table" and {GLOBAL}.ids or {{}}; '
        f"{GLOBAL}.ids[{ws}] = {{{entries}}}"
    )


def lua_replace_all(session: str, workspaces: Mapping[str, Sequence[str]]) -> str:
    """Lua expression replacing the whole global table (config reload resync)."""
    if not workspaces:
        return f"{GLOBAL} = nil"
    parts = []
    for ws_id, ids in workspaces.items():
        entries = ", ".join(f"[{lua_quote(str(i))}] = true" for i in ids)
        parts.append(f"[{lua_quote(ws_id)}] = {{{entries}}}")
    return f"{GLOBAL} = {{ session = {lua_quote(session)}, ids = {{{', '.join(parts)}}}}}"


def strict_state(ws: str) -> dict[str, Any] | None:
    """Read and strictly validate one Hyprland cascade record for this session."""
    session = cs.session_fingerprint("hyprland")
    if not cs._valid_session(session):
        return None
    key = cs.ws_key(ws)
    raw = cs._secure_read_json(cs.state_path("hyprland", key), "cascade state")
    if not isinstance(raw, dict):
        return None
    if type(raw.get("version")) is not int or raw["version"] != cs.VERSION:
        return None
    if raw.get("wm") != "hyprland":
        return None
    if not isinstance(raw.get("ws_id"), str) or raw["ws_id"] != key:
        return None
    stored_session = raw.get("session")
    if not cs._valid_session(stored_session) or stored_session != session:
        return None
    ids = raw.get("ids")
    if not isinstance(ids, list) or not ids:
        return None
    if not all(isinstance(i, str) and _ID_RE.fullmatch(i) for i in ids):
        return None
    if len(set(ids)) != len(ids):
        return None
    ts = raw.get("ts")
    if "ts" in raw and (isinstance(ts, bool) or not isinstance(ts, (int, float))):
        return None
    return {"ws_id": key, "session": stored_session, "ids": ids}


def append_only(address: str, ws: str) -> int:
    """Append address to active state and sync the Lua table for that workspace."""
    if not wf.HYPRLAND_ADDRESS.fullmatch(address):
        print(f"cascade-hypr-open: invalid window address {address!r}", file=sys.stderr)
        return 2
    if not _WS_RE.fullmatch(ws) or cs.ws_key(ws) != ws:
        print(f"cascade-hypr-open: invalid workspace {ws!r}", file=sys.stderr)
        return 2
    with wf.wm_lock("hyprland"):
        state = strict_state(ws)
        if state is None or address in state["ids"]:
            return 0
        payload = cs.append_id("hyprland", ws, address, session=state["session"])
        if payload is None:
            return 0
        hypr_eval(lua_set_ws(payload["session"], payload["ws_id"], payload["ids"]))
    return 0


def sync() -> int:
    """Rebuild the Lua global from all strictly valid durable cascade states."""
    session = cs.session_fingerprint("hyprland")
    if not cs._valid_session(session):
        return 0
    # Same per-WM lock as toggle/append: read state and publish one consistent eval.
    with wf.wm_lock("hyprland"):
        try:
            names = sorted(os.listdir(wf.lock_dir()))
        except OSError as exc:
            raise wf.ToggleError(f"cannot list cascade state: {exc}") from exc
        workspaces: dict[str, list[str]] = {}
        for name in names:
            if not name.startswith(_SYNC_PREFIX) or not name.endswith(".json"):
                continue
            key = name[len(_SYNC_PREFIX) : -len(".json")]
            if not _WS_RE.fullmatch(key) or cs.ws_key(key) != key:
                continue
            state = strict_state(key)
            if state is not None:
                workspaces[key] = state["ids"]
        hypr_eval(lua_replace_all(session, workspaces))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse --append-only or --sync and report failures on stderr."""
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) == 1 and args[0] == "--sync":
            return sync()
        if len(args) == 3 and args[0] == "--append-only":
            return append_only(args[1], args[2])
        print(
            "usage: wm-cascade.sh hypr-open --append-only <window-address> <ws>|--sync",
            file=sys.stderr,
        )
        return 2
    except (wf.ToggleError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"cascade-hypr-open: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
