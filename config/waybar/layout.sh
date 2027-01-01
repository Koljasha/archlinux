#!/usr/bin/env bash

#
# Адаптер Waybar для индикатора раскладки: иконка и клик для Hyprland/Sway/Niri.
# Waybar-сторона живёт здесь, WM-состояние — в ~/.config/<wm>/.
# Глиф без перевода строки: tiling `\uf0db`, niri/scrolling и вкладки `\uf0c9`,
# max/monocle `\uf2d0`. Байты UTF-8 прописаны явно: `\u`-escape printf зависит от локали Waybar.
#
# Вызовы: icon hyprland|sway|niri — только чтение; быстрый путь без форков;
#         click hyprland|sway|niri — действие W-w и немедленное обновление иконки;
#         preset niri — W-S-w (switch-preset-column-width) + обновление иконки.
# Hyprland: состояние стола из каталога layout-cycle; быстрый путь — state.json
# вотчера wsbar.py (backend hyprland, active > 0), фолбэк — hyprctl + jq.
# Sway: иконка — ближайший реальный layout предка сфокусированного контейнера
# из swaymsg -t get_tree; при сбое — `\uf0db`, чтобы не ронять Waybar.
# Niri: иконка показывает режим активного стола из state.json вотчера
# layout_watch.py (быстрый путь: ready + живой pid); `\uf0c9` — niri,
# `\uf2d0` — max; отсутствие state, мёртвый pid или ошибка — `\uf0c9`.
# Клик (W-w) — toggle режима стола: nc -> ctl.sock вотчера (быстрый путь),
# фолбэк layout_watch.py только если nc недоступен; сигнал 10 только при успехе.
# preset — по-прежнему niri msg switch-preset-column-width (W-S-w) + сигнал 10.
#

set -euo pipefail

state_dir="${XDG_RUNTIME_DIR:-/tmp}/hyprland-layout-cycle"
# Фолбэк совпадает с wsbar.py Store.default(): XDG_RUNTIME_DIR либо ~/.cache.
wsbar_state="${XDG_RUNTIME_DIR:-/tmp}/waybar-wsbar/state.json"
if [[ -z ${XDG_RUNTIME_DIR:-} ]]; then
    wsbar_state="${XDG_CACHE_HOME:-$HOME/.cache}/waybar-wsbar/state.json"
fi

usage() {
    printf 'Использование: %s icon hyprland|sway|niri | click hyprland|sway|niri | preset niri\n' "$0" >&2
    exit 2
}

[[ $# -eq 2 ]] || usage
action=$1
wm=$2
case $action in
icon | click | preset) ;;
*) usage ;;
esac
case $wm in
hyprland | sway | niri) ;;
*) usage ;;
esac
# preset — только Niri (W-S-w); остальные сочетания остаются прежними.
[[ $action != preset || $wm == niri ]] || usage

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
        if ((id >= 5)); then layout=monocle; else layout=scrolling; fi
    fi
    if [[ $layout == monocle ]]; then
        printf '\357\213\220'
        return 0
    fi
    pair=$(read_pair "$id" 2>/dev/null) || pair=niri
    if [[ $pair == tiling ]]; then printf '\357\203\233'; else printf '\357\203\211'; fi
}

icon_sway() {
    # Во время каскада (все окна плавают) реального layout в дереве нет:
    # сначала берём сохранённое состояние W-w, иначе — ближайший предок из дерева.
    local query layout=''
    layout=$("$HOME/.config/scripts/wm-floating.sh" layout sway state 2>/dev/null) || layout=''
    if [[ -z $layout ]]; then
        # Pre-order ..: все предки сфокусированного узла (у них есть focused-потомок).
        # Последний layout, отличный от none, — ближайший предок с реальной раскладкой.
        query='def hasfocused: (.focused? == true) or any((.nodes[]?, .floating_nodes[]?); hasfocused);
[.. | select(hasfocused) | .layout? // empty | select(. != "none")] | last // "split"'
        if command -v swaymsg >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
            layout=$(swaymsg -t get_tree 2>/dev/null | jq -r "$query" 2>/dev/null) || layout=''
        fi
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
    # Те же токены, что W-w: split<->tabbed, в т.ч. по сохранённому состоянию
    # при плавающих окнах; сигнал 10 обновляет иконку сразу.
    "$HOME/.config/scripts/wm-floating.sh" layout sway toggle || return 1
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

icon_niri() {
    # Быстрый путь: только чтение state.json вотчера, без niri msg и jq.
    # Niri (\uf0c9) по умолчанию; Max (\uf2d0) только при активном режиме max.
    local state_file state pid re_pid='"pid":([0-9]+)'
    if [[ -n ${XDG_RUNTIME_DIR:-} ]]; then
        state_file="${XDG_RUNTIME_DIR}/niri-layout-watch/state.json"
    else
        state_file="${XDG_CACHE_HOME:-$HOME/.cache}/niri-layout-watch/state.json"
    fi
    [[ -r $state_file ]] || {
        printf '\357\203\211'
        return 0
    }
    state=$(<"$state_file") || {
        printf '\357\203\211'
        return 0
    }
    [[ $state == *'"ready":true'* ]] || {
        printf '\357\203\211'
        return 0
    }
    if [[ $state =~ $re_pid ]]; then
        pid=${BASH_REMATCH[1]}
        pid=$((10#$pid))
        if ! kill -0 "$pid" 2>/dev/null; then
            printf '\357\203\211'
            return 0
        fi
    else
        printf '\357\203\211'
        return 0
    fi
    if [[ $state == *'"active_mode":"max"'* ]]; then
        printf '\357\213\220'
    else
        printf '\357\203\211'
    fi
}

click_niri() {
    # W-w:toggle режима стола: nc -> ctl.sock вотчера, сигнал 10 только при успехе.
    # Фолбэк на layout_watch.py — только если nc недоступен; при неоднозначном
    # ответе ctl не повторяем toggle и не сигналим.
    local ctl_sock re_ok='^[[:space:]]*\{"Ok"' reply
    if [[ -n ${XDG_RUNTIME_DIR:-} ]]; then
        ctl_sock="${XDG_RUNTIME_DIR}/niri-layout-watch/ctl.sock"
    else
        ctl_sock="${XDG_CACHE_HOME:-$HOME/.cache}/niri-layout-watch/ctl.sock"
    fi
    if command -v nc >/dev/null 2>&1; then
        [[ -S $ctl_sock ]] || return 1
        reply="$(printf '{"cmd":"toggle"}\n' | nc -U -N -w 1 "$ctl_sock" 2>/dev/null)" || return 1
        [[ $reply =~ $re_ok ]] || return 1
    else
        "$HOME/.config/niri/layout_watch.py" toggle >/dev/null 2>&1 || return 1
    fi
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

preset_niri() {
    # Тот же W-S-w: switch-preset-column-width; сигнал 10 обновляет иконку сразу.
    # При отсутствии niri или ошибке действия не сигналим (код 1).
    command -v niri >/dev/null 2>&1 || return 1
    niri msg action switch-preset-column-width >/dev/null 2>&1 || return 1
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

case "$action-$wm" in
icon-hyprland) icon_hyprland ;;
icon-sway) icon_sway ;;
icon-niri) icon_niri ;;
click-hyprland) click_hyprland ;;
click-sway) click_sway ;;
click-niri) click_niri ;;
preset-niri) preset_niri ;;
esac
