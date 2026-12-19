#!/usr/bin/env bash

#
# Адаптер Waybar для индикатора раскладки: иконка и клик для Sway/Hyprland.
# Waybar-сторона живёт здесь, WM-состояние — в ~/.config/<wm>/.
# Глиф без перевода строки: tiling `\uf0db`, вкладки `\uf0c9`, monocle `\uf2d0`.
# Байты UTF-8 прописаны явно: `\u`-escape printf зависит от локали Waybar.
#
# Вызовы: icon hyprland|sway — только чтение; быстрый путь без форков;
#         click hyprland|sway — действие W-w и немедленное обновление иконки.
# Hyprland: состояние стола из каталога layout-cycle; быстрый путь — state.json
# вотчера wsbar.py (backend hyprland, active > 0), фолбэк — hyprctl + jq.
# Sway: иконка — ближайший реальный layout предка сфокусированного контейнера
# из swaymsg -t get_tree; при сбое — `\uf0db`, чтобы не ронять Waybar.
#

set -euo pipefail

state_dir="${XDG_RUNTIME_DIR:-/tmp}/hyprland-layout-cycle"
# Фолбэк совпадает с wsbar.py Store.default(): XDG_RUNTIME_DIR либо ~/.cache.
wsbar_state="${XDG_RUNTIME_DIR:-/tmp}/waybar-wsbar/state.json"
if [[ -z ${XDG_RUNTIME_DIR:-} ]]; then
    wsbar_state="${XDG_CACHE_HOME:-$HOME/.cache}/waybar-wsbar/state.json"
fi

usage() {
    printf 'Использование: %s icon hyprland|sway | click hyprland|sway\n' "$0" >&2
    exit 2
}

[[ $# -eq 2 ]] || usage
action=$1
wm=$2
case $action in
icon | click) ;;
*) usage ;;
esac
case $wm in
hyprland | sway) ;;
*) usage ;;
esac

read_field() {
    local out
    command -v hyprctl >/dev/null 2>&1 || return 1
    command -v jq >/dev/null 2>&1 || return 1
    [[ -n ${HYPRLAND_INSTANCE_SIGNATURE-} ]] || return 1
    out=$(hyprctl -j activeworkspace 2>/dev/null) || return 1
    printf '%s\n' "$out" | jq -r --arg f "$1" '.[$f] // empty' 2>/dev/null
}

read_pair() {
    local file="$state_dir/ws-$1.pair" value
    [[ -r $file ]] || return 1
    value=$(<"$file")
    case $value in
    niri | tiling) printf '%s\n' "$value" ;;
    *) return 1 ;;
    esac
}

read_layout() {
    local file="$state_dir/ws-$1.layout" value
    [[ -r $file ]] || return 1
    value=$(<"$file")
    case $value in
    dwindle | scrolling | monocle) printf '%s\n' "$value" ;;
    *) return 1 ;;
    esac
}

icon_hyprland() {
    local re_backend='"backend"[[:space:]]*:[[:space:]]*"hyprland"'
    local re_active='"active"[[:space:]]*:[[:space:]]*([0-9]+)'
    local state_json candidate id=0 layout pair
    if [[ -r $wsbar_state ]]; then
        state_json=$(<"$wsbar_state")
        if [[ $state_json =~ $re_backend ]] && [[ $state_json =~ $re_active ]]; then
            candidate=${BASH_REMATCH[1]}
            if [[ $candidate =~ ^[0-9]+$ ]] && ((10#$candidate > 0)); then
                id=$((10#$candidate))
            fi
        fi
    fi
    # Нет валидного active из state.json — прежний путь через hyprctl + jq.
    if ((id == 0)); then
        id=$(read_field id 2>/dev/null) || id=0
        [[ $id =~ ^[0-9]+$ ]] || id=0
    fi
    layout=$(read_layout "$id" 2>/dev/null) || layout=''
    if [[ -z $layout ]]; then
        # Старое состояние без .layout: фолбэк по номеру стола.
        if ((id >= 4)); then layout=monocle; else layout=scrolling; fi
    fi
    if [[ $layout == monocle ]]; then
        printf '\357\213\220'
        return 0
    fi
    pair=$(read_pair "$id" 2>/dev/null) || pair=niri
    if [[ $pair == tiling ]]; then printf '\357\203\233'; else printf '\357\203\211'; fi
}

icon_sway() {
    # Pre-order ..: все предки сфокусированного узла (у них есть focused-потомок).
    # Последний layout, отличный от none, — ближайший предок с реальной раскладкой.
    local query layout=''
    query='def hasfocused: (.focused? == true) or any((.nodes[]?, .floating_nodes[]?); hasfocused);
[.. | select(hasfocused) | .layout? // empty | select(. != "none")] | last // "split"'
    if command -v swaymsg >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
        layout=$(swaymsg -t get_tree 2>/dev/null | jq -r "$query" 2>/dev/null) || layout=''
    fi
    case $layout in
    tabbed | stacked) printf '\357\203\211' ;;
    *) printf '\357\203\233' ;;
    esac
}

click_hyprland() {
    # Один сигнал шлёт layout-cycle.sh после успешного применения.
    exec "$HOME/.config/hypr/layout-cycle.sh" cycle
}

click_sway() {
    # Те же токены, что W-w: split<->tabbed; сигнал 10 обновляет иконку сразу.
    swaymsg layout toggle split tabbed || return 1
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

case "$action-$wm" in
icon-hyprland) icon_hyprland ;;
icon-sway) icon_sway ;;
click-hyprland) click_hyprland ;;
click-sway) click_sway ;;
esac
