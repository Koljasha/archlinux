#!/usr/bin/env bash

#
# Раскладка и пара режимов ДЛЯ ТЕКУЩЕГО СТОЛА: все 10 столов независимы.
# Пары: niri-max (scrolling <-> monocle) и tiling-max (dwindle <-> monocle).
# Пара по умолчанию — niri-max; столы 1-4 стартуют в scrolling, 5-10 — в
# monocle (эти значения заданы в workspaces.lua, здесь только переключения).
#
# Команды: cycle | toggle-pair
#   cycle       — W-w / клик Waybar: monocle <-> non-max текущей пары
#   toggle-pair — W-S-w: смена пары; если не monocle, сразу смена non-max
# Глиф для Waybar отдаёт ~/.config/waybar/layout.sh icon hyprland (только чтение).
# Состояние: $state_dir/ws-<id>.pair и ws-<id>.layout (0600; каталог 0700, umask 077).
# Применение: hyprctl eval 'hl.workspace_rule({workspace="<id>", layout="...",
#   gaps_in=3, gaps_out=...})' — replaceOrAdd+mergeLeft сохраняет default_name.
# Живая проверка: запускать только в Hyprland-сессии.
#

set -u

umask 077

state_dir="${XDG_RUNTIME_DIR:-/tmp}/hyprland-layout-cycle"
mode=${1:-cycle}

case $mode in
cycle | toggle-pair) ;;
*)
    printf 'Использование: %s [cycle|toggle-pair]\n' "$0" >&2
    exit 2
    ;;
esac

# Обе команды пишут раскладку (`toggle-pair` — также пару).
if ! install -d -m 700 "$state_dir"; then
    printf '%s: не удалось создать каталог %s\n' "$0" "$state_dir" >&2
    exit 1
fi

# Читает поле $1 из activeworkspace (`hyprctl -j` + jq): аргумент — имя поля,
# stdout — значение (пустое поле даёт пустой stdout); код 1 — нет hyprctl/jq
# или подписи сессии. Побочных эффектов нет.
# Поля activeworkspace: id и tiledLayout (проверено в исходниках 0.57.2).
read_field() {
    local out
    command -v hyprctl >/dev/null 2>&1 || return 1
    command -v jq >/dev/null 2>&1 || return 1
    [[ -n ${HYPRLAND_INSTANCE_SIGNATURE-} ]] || return 1
    out=$(hyprctl -j activeworkspace 2>/dev/null) || return 1
    printf '%s\n' "$out" | jq -r --arg f "$1" '.[$f] // empty' 2>/dev/null
}

# Читает пару стола $1 из $state_dir/ws-$1.pair: stdout — niri или tiling;
# код 1 — файл нечитаем либо значение неизвестно. Без побочных эффектов.
read_pair() {
    local file="$state_dir/ws-$1.pair" value
    [[ -r $file ]] || return 1
    value=$(<"$file")
    case $value in
    niri | tiling) printf '%s\n' "$value" ;;
    *) return 1 ;;
    esac
}

# Читает раскладку стола $1 из $state_dir/ws-$1.layout: stdout — dwindle,
# scrolling или monocle; код 1 — файл нечитаем/неизвестен. Без эффектов.
read_layout() {
    local file="$state_dir/ws-$1.layout" value
    [[ -r $file ]] || return 1
    value=$(<"$file")
    case $value in
    dwindle | scrolling | monocle) printf '%s\n' "$value" ;;
    *) return 1 ;;
    esac
}

# Атомарно сохраняет пару $2 стола $1 в $state_dir/ws-$1.pair (0600)
# через временный файл; при ошибке удаляет его и возвращает 1, иначе 0.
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

# Атомарно сохраняет раскладку $2 стола $1 в $state_dir/ws-$1.layout (0600)
# через временный файл; при ошибке удаляет его и возвращает 1, иначе 0.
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

# Шлёт waybar сигнал RTMIN+10 (fallback 44) обновить глиф раскладки;
# аргументов нет, ошибки подавлены, код возврата 0.
signal_waybar() {
    local sig
    sig=$(kill -l RTMIN+10 2>/dev/null) || sig=44
    pkill -u "${UID:-$(id -u)}" -x -"$sig" waybar 2>/dev/null || true
}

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
    if ((id >= 5)); then layout=monocle; else layout=scrolling; fi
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

# Состояние сохраняется только после успешного применения; глиф обновляем сигналом 10.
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
