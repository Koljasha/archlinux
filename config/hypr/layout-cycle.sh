#!/usr/bin/env bash

#
# Раскладка и пара режимов ДЛЯ ТЕКУЩЕГО СТОЛА: все 10 столов независимы.
# Пары: niri-max (scrolling <-> monocle) и tiling-max (dwindle <-> monocle).
# Пара по умолчанию — niri-max; столы 1-3 стартуют в scrolling, 4-10 — в
# monocle (эти значения заданы в workspaces.lua, здесь только переключения).
#
# Команды: cycle | toggle-pair | icon
#   cycle       — W-w / клик Waybar: monocle <-> non-max текущей пары
#   toggle-pair — W-S-w: смена пары; если не monocle, сразу смена non-max
#   icon        — глиф раскладки/пары для Waybar, без перевода строки:
#                 monocle `\uf2d0`; non-max: tiling `\uf0db`, niri `\uf0c9`.
# Состояние: $state_dir/ws-<id>.pair и ws-<id>.layout (0600; каталог 0700, umask 077).
# Применение: hyprctl eval 'hl.workspace_rule({workspace="<id>", layout="...",
#   gaps_in=3, gaps_out=...})' — replaceOrAdd+mergeLeft сохраняет default_name.
# Живая проверка: запускать только в Hyprland-сессии.
#

set -u

umask 077

state_dir="${XDG_RUNTIME_DIR:-/tmp}/hyprland-layout-cycle"
# Быстрый путь для icon: состояние Waybar (backend/active), чтение без форков.
# Фолбэк совпадает с wsbar.py Store.default(): XDG_CACHE_HOME либо ~/.cache.
wsbar_state="${XDG_RUNTIME_DIR:-/tmp}/waybar-wsbar/state.json"
if [[ -z ${XDG_RUNTIME_DIR:-} ]]; then
    wsbar_state="${XDG_CACHE_HOME:-$HOME/.cache}/waybar-wsbar/state.json"
fi
mode=${1:-cycle}

case $mode in
cycle | toggle-pair | icon) ;;
*)
    printf 'Использование: %s [cycle|toggle-pair|icon]\n' "$0" >&2
    exit 2
    ;;
esac

# icon только читает и не создаёт каталог; остальные пишут раскладку (`toggle-pair` — также пару).
if [[ $mode != icon ]]; then
    if ! install -d -m 700 "$state_dir"; then
        printf '%s: не удалось создать каталог %s\n' "$0" "$state_dir" >&2
        exit 1
    fi
fi

# Поля activeworkspace: id и tiledLayout (проверено в исходниках 0.57.2).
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

write_pair() {
    local file="$state_dir/ws-$1.pair" tmp="$state_dir/ws-$1.pair.$$"
    printf '%s\n' "$2" >"$tmp" || {
        rm -f "$tmp"
        return 1
    }
    chmod 600 "$tmp" || {
        rm -f "$tmp"
        return 1
    }
    mv -f "$tmp" "$file" || {
        rm -f "$tmp"
        return 1
    }
}

write_layout() {
    local file="$state_dir/ws-$1.layout" tmp="$state_dir/ws-$1.layout.$$"
    printf '%s\n' "$2" >"$tmp" || {
        rm -f "$tmp"
        return 1
    }
    chmod 600 "$tmp" || {
        rm -f "$tmp"
        return 1
    }
    mv -f "$tmp" "$file" || {
        rm -f "$tmp"
        return 1
    }
}

signal_waybar() {
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

# icon: только чтение; без состояния — фолбэк по номеру стола (niri/max).
if [[ $mode == icon ]]; then
    re_backend='"backend"[[:space:]]*:[[:space:]]*"hyprland"'
    re_active='"active"[[:space:]]*:[[:space:]]*([0-9]+)'
    icon_id=0
    if [[ -r $wsbar_state ]]; then
        state_json=$(<"$wsbar_state")
        if [[ $state_json =~ $re_backend ]]; then
            if [[ $state_json =~ $re_active ]]; then
                candidate=${BASH_REMATCH[1]}
                if [[ $candidate =~ ^[0-9]+$ ]] && ((10#$candidate > 0)); then
                    icon_id=$((10#$candidate))
                fi
            fi
        fi
    fi
    # Нет валидного active из state.json — прежний путь через hyprctl + jq.
    if ((icon_id == 0)); then
        icon_id=$(read_field id 2>/dev/null) || icon_id=0
        [[ $icon_id =~ ^[0-9]+$ ]] || icon_id=0
    fi
    layout=$(read_layout "$icon_id" 2>/dev/null) || layout=''
    if [[ -z $layout ]]; then
        # Старое состояние без .layout: фолбэк по номеру стола.
        if ((icon_id >= 4)); then layout=monocle; else layout=scrolling; fi
    fi
    if [[ $layout == monocle ]]; then
        printf '\uf2d0'
        exit 0
    fi
    pair=$(read_pair "$icon_id" 2>/dev/null) || pair=niri
    if [[ $pair == tiling ]]; then
        printf '\uf0db'
    else
        printf '\uf0c9'
    fi
    exit 0
fi

id=$(read_field id 2>/dev/null) || {
    printf '%s: не удалось получить id текущего стола\n' "$0" >&2
    exit 1
}
[[ $id =~ ^[0-9]+$ ]] || {
    printf '%s: некорректный id стола: %s\n' "$0" "$id" >&2
    exit 1
}

layout=$(read_field tiledLayout 2>/dev/null) || layout=''
case $layout in
dwindle | scrolling | monocle) ;;
*)
    # Селектор пуст/неизвестен — стартовое значение по номеру стола.
    if ((id >= 4)); then layout=monocle; else layout=scrolling; fi
    ;;
esac

pair=$(read_pair "$id" 2>/dev/null) || pair=niri

if [[ $mode == cycle ]]; then
    if [[ $layout == monocle ]]; then
        if [[ $pair == niri ]]; then layout=scrolling; else layout=dwindle; fi
    else
        layout=monocle
    fi
else
    if [[ $pair == niri ]]; then newpair=tiling; else newpair=niri; fi
    if [[ $layout != monocle ]]; then
        if [[ $newpair == niri ]]; then layout=scrolling; else layout=dwindle; fi
    fi
    pair=$newpair
fi

# Геометрия 0.57.2: у dwindle/monocle внешний отступ = gaps_out;
# scrolling добавляет gaps_in слева/справа даже у края. Поэтому:
#   dwindle/scrolling — внешние 3 px, внутренние 3+3=6;
#   monocle — внешние 1 px (gaps_in в нём не используется).
case $layout in
dwindle) gaps_lua='3' ;;
scrolling) gaps_lua='{ top = 3, right = 0, bottom = 3, left = 0 }' ;;
monocle) gaps_lua='1' ;;
esac

code="hl.workspace_rule({workspace=\"$id\", layout=\"$layout\", gaps_in=3, gaps_out=$gaps_lua})"
if ! hyprctl eval "$code" >/dev/null 2>&1; then
    printf '%s: hyprctl eval не применил %s на столе %s\n' "$0" "$layout" "$id" >&2
    exit 1
fi

# Состояние сохраняется только после успешного применения; глиф обновляем сигналом.
if ! write_layout "$id" "$layout"; then
    printf '%s: не удалось сохранить раскладку стола %s\n' "$0" "$id" >&2
    exit 1
fi
if [[ $mode == toggle-pair ]]; then
    if ! write_pair "$id" "$pair"; then
        printf '%s: не удалось сохранить пару стола %s\n' "$0" "$id" >&2
        exit 1
    fi
fi
signal_waybar
