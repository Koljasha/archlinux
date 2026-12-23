#!/usr/bin/env bash

#
# Polybar: подстановка имён интерфейсов eth/wifi в base.ini.
#
# По умолчанию работает с ~/.config/polybar; при передаче каталога — с указанным
# (packages вызывает скрипт на временной копии до установки, не меняя
# управляемый base.ini на каждом запуске).
#

set -u

target_dir=${1:-"$HOME/.config/polybar"}
base="$target_dir/base.ini"

[[ -f $base ]] || {
    echo "нет base.ini: $base" >&2
    exit 1
}
if ! command -v nmcli >/dev/null 2>&1; then
    echo "nmcli не найден, подстановка интерфейсов пропущена" >&2
    exit 0
fi
if ! device_list=$(nmcli device 2>/dev/null); then
    echo "nmcli device завершился ошибкой, подстановка пропущена" >&2
    exit 0
fi

ethernet=$(printf '%s\n' "$device_list" | awk '$2 == "ethernet" {print $1; exit}')
wifi=$(printf '%s\n' "$device_list" | awk '$2 == "wifi" {print $1; exit}')

esc_sed() { printf '%s' "$1" | sed 's/[&|\/\\]/\\&/g'; }

tmp=$(mktemp "${base}.tmp.XXXXXX") || exit 1
if ! cp -p -- "$base" "$tmp"; then
    rm -f -- "$tmp"
    exit 1
fi
if [[ -n $ethernet ]]; then
    sed -i "/^\[module\/eth\]/,/^\[/ s/^interface = .*/interface = $(esc_sed "$ethernet")/" "$tmp" ||
        {
            rm -f -- "$tmp"
            exit 1
        }
fi
if [[ -n $wifi ]]; then
    sed -i "/^\[module\/wlan\]/,/^\[/ s/^interface = .*/interface = $(esc_sed "$wifi")/" "$tmp" ||
        {
            rm -f -- "$tmp"
            exit 1
        }
fi
if cmp -s -- "$base" "$tmp"; then
    rm -f -- "$tmp"
    exit 0
fi
mode=$(stat -c %a -- "$base") || {
    rm -f -- "$tmp"
    exit 1
}
chmod "$mode" -- "$tmp" || {
    rm -f -- "$tmp"
    exit 1
}
mv -f -- "$tmp" "$base" || {
    rm -f -- "$tmp"
    exit 1
}
