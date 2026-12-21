#!/usr/bin/env bash

#
# Индикатор масштаба обзора Niri (W-Space) для Waybar: печатает NN% только
# когда обзор открыт, иначе — ничего (пустой вывод скрывает модуль).
# Быстрый путь: state.json вотчера layout_watch.py и overview-zoom.kdl,
# без niri msg и jq. Сигнал 12 (custom/zoom) обновляет модуль сразу после изменения.
# Модуль только отображает значение: аргументы игнорируются, кликов и записи нет.
#

set -euo pipefail

state_dir="${XDG_RUNTIME_DIR:-/tmp}/niri-layout-watch"
re_pid='"pid":([0-9]+)'

# Целый процент из значения zoom: 0.30 -> 30, 0.45 -> 45; диапазон 25..75.
percent_of() {
    local zoom="$1" whole frac percent extra
    if [[ ! $zoom =~ ^([0-9]+)([.]([0-9]+))?$ ]]; then
        printf '%s' 50
        return 0
    fi
    whole=${BASH_REMATCH[1]}
    frac="${BASH_REMATCH[3]:-0}00"
    percent=$((10#$whole * 100 + 10#${frac:0:2}))
    extra=${frac:2:1}
    if ((10#$extra >= 5)); then
        percent=$((percent + 1))
    fi
    if ((percent < 25)); then percent=25; fi
    if ((percent > 75)); then percent=75; fi
    printf '%d' "$percent"
}

# Строка «zoom <число>» из KDL; пробелы в конце допустимы, любой другой
# суффикс (включая комментарий) — мусор. Отсутствие/мусор — 0.50 (50%).
zoom_value() {
    local file="$1" line value=''
    [[ -r $file ]] || {
        printf '%s' 0.50
        return 0
    }
    while IFS= read -r line || [[ -n $line ]]; do
        if [[ $line =~ ^[[:space:]]*zoom[[:space:]]+([0-9]+([.][0-9]+)?)[[:space:]]*$ ]]; then
            value=${BASH_REMATCH[1]}
            break
        fi
    done <"$file"
    printf '%s' "${value:-0.50}"
}

state_file="$state_dir/state.json"
[[ -r $state_file ]] || exit 0
state=$(<"$state_file") || exit 0
[[ $state == *'"ready":true'* ]] || exit 0
if [[ $state =~ $re_pid ]]; then
    pid=$((10#${BASH_REMATCH[1]}))
else
    exit 0
fi
kill -0 "$pid" 2>/dev/null || exit 0
[[ $state == *'"overview_open":true'* ]] || exit 0

printf '%s%%' "$(percent_of "$(zoom_value "$HOME/.config/niri/overview-zoom.kdl")")"
