#!/usr/bin/env bash

#
# циклический перебор окон активного стола (Alt+Tab)
#
# Использование: cycle-window.sh next|prev
#
# next — следующее окно по кругу (1-2-3-4-1), prev — предыдущее (4-3-2-1).
# Порядок: тайловые окна по позиции в scrolling-раскладке, затем плавающие
# по id. Текущее окно — из focused-window или is_focused в списке окон.
#

set -euo pipefail

# Печатает в stderr справку next|prev; аргументов нет, код 0
# (вызывающий сам завершается с кодом 2).
usage() {
    printf 'Использование: %s next|prev\n' "${0##*/}" >&2
}

direction="${1:-}"
case "$direction" in
next | prev) ;;
*)
    usage
    exit 2
    ;;
esac

focused_json="$(niri msg --json focused-window)" || exit 1
workspaces_json="$(niri msg --json workspaces)" || exit 1
windows_json="$(niri msg --json windows)" || exit 1

target="$(
    FOCUSED_JSON="$focused_json" \
        WORKSPACES_JSON="$workspaces_json" \
        WINDOWS_JSON="$windows_json" \
        DIRECTION="$direction" \
        python3 -B - <<'PY'
import json
import os
import sys


def load(name):
    raw = os.environ[name]
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        print(f"cycle-window.sh: неверный JSON ({name}): {exc}", file=sys.stderr)
        sys.exit(1)


focused = load("FOCUSED_JSON")
workspaces = load("WORKSPACES_JSON")
windows = load("WINDOWS_JSON")

active_ws = focused.get("workspace_id") if isinstance(focused, dict) else None
if active_ws is None:
    for ws in (workspaces if isinstance(workspaces, list) else []):
        if isinstance(ws, dict) and ws.get("is_focused"):
            active_ws = ws.get("id")
            break

if active_ws is None or not isinstance(windows, list):
    sys.exit(0)

current = focused.get("id") if isinstance(focused, dict) else None


def helper(w):
    for field in ("title", "app_id"):
        value = w.get(field) or ""
        if value.startswith("ueberzugpp"):
            return True
    return False


def order_key(w):
    layout = w.get("layout") or {}
    pos = layout.get("pos_in_scrolling_layout")
    if w.get("is_floating") or not isinstance(pos, list) or len(pos) < 2:
        group, col, row = 1, 0, 0
    else:
        group, col, row = 0, pos[0], pos[1]
    return (group, col, row, w.get("id", 0))


candidates = [
    w for w in windows
    if isinstance(w, dict)
    and w.get("workspace_id") == active_ws
    and not helper(w)
]
candidates.sort(key=order_key)

ids = [w["id"] for w in candidates]
if len(ids) <= 1:
    sys.exit(0)

if current not in ids:
    current = next((w.get("id") for w in candidates if w.get("is_focused")), None)

step = 1 if os.environ["DIRECTION"] == "next" else -1
if current in ids:
    idx = ids.index(current)
    target = ids[(idx + step) % len(ids)]
else:
    target = ids[0] if step == 1 else ids[-1]

print(target)
PY
)"

# Пустой target (одно окно, нет окон, нет активного стола) — ничего не фокусируем.
[[ -n $target ]] || exit 0

niri msg action focus-window --id "$target"
