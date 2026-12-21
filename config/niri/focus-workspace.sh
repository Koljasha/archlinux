#!/usr/bin/env bash

#
# циклический перебор непустых/активных именованных столов (Alt+Ctrl+Left/Right/H/L)
#
# Использование: focus-workspace.sh prev|next
#
# prev — предыдущий, next — следующий стол по кругу среди видимых: именованный
# стол под фокусом/активный либо с окнами. Пустые именованные столы и динамический
# #11 (без имени) пропускаются. Порядок — по idx; текущий — is_focused
# (fallback is_active). Аналог Sway prev_on_output/next_on_output,
# Hyprland m-1/m+1, Qtile prev/next_group с skip_empty=True.
#

set -euo pipefail

# Печатает в stderr справку prev|next; аргументов нет, внутри exit 2
# (завершает весь скрипт с кодом 2).
usage() {
    printf 'Использование: %s prev|next\n' "${0##*/}" >&2
}

direction="${1:-}"
if (($# != 1)); then
    usage
    exit 2
fi
case "$direction" in
next | prev) ;;
*)
    usage
    exit 2
    ;;
esac

workspaces_json="$(niri msg --json workspaces)" || exit 1
windows_json="$(niri msg --json windows)" || exit 1

target="$(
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
        print(f"focus-workspace.sh: неверный JSON ({name}): {exc}", file=sys.stderr)
        sys.exit(1)


workspaces = load("WORKSPACES_JSON")
windows = load("WINDOWS_JSON")

if not isinstance(workspaces, list) or not isinstance(windows, list):
    sys.exit(1)

# Столы с окнами (окно может быть на столе без active_window_id).
populated = set()
for w in windows:
    if isinstance(w, dict):
        wsid = w.get("workspace_id")
        if isinstance(wsid, int) and not isinstance(wsid, bool):
            populated.add(wsid)

visible = []
for ws in workspaces:
    if not isinstance(ws, dict):
        continue
    name = ws.get("name")
    if not isinstance(name, str) or not name:
        continue  # динамический #11 без имени
    wsid = ws.get("id")
    active_win = ws.get("active_window_id")
    has_windows = (
        isinstance(active_win, int) and not isinstance(active_win, bool)
    ) or (isinstance(wsid, int) and wsid in populated)
    if ws.get("is_focused") or ws.get("is_active") or has_windows:
        visible.append((ws.get("idx"), name, bool(ws.get("is_focused")), bool(ws.get("is_active"))))

if len(visible) < 2:
    sys.exit(0)

visible.sort(key=lambda item: item[0] if isinstance(item[0], int) else 255)

# Текущий: is_focused, иначе is_active.
current_pos = next((i for i, item in enumerate(visible) if item[2]), None)
if current_pos is None:
    current_pos = next((i for i, item in enumerate(visible) if item[3]), None)
if current_pos is None:
    sys.exit(0)

step = 1 if os.environ["DIRECTION"] == "next" else -1
print(visible[(current_pos + step) % len(visible)][1])
PY
)" || exit 1

# Пустой target (меньше двух видимых, нет текущего стола) — ничего не фокусируем.
[[ -n $target ]] || exit 0

niri msg action focus-workspace "$target"
