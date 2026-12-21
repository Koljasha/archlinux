#!/usr/bin/env bash

#
# показываем и запускаем|останавливаем службу sing-box
#

HERE=$(readlink -f "$0")
HERE=${HERE%/*}
# shellcheck source=wm.sh
source "$HERE/wm.sh"

if (($# == 0)); then
    status=$(systemctl is-active sing-box.service)
    # Быстрый путь только для waybar-сессий: WM_NAME экспортирует autostart.sh,
    # сокет задаёт сессия композитора. Посторонние сокеты не меняют вид вывода:
    # при несовпадении — обычная детекция через wm_bar_kind.
    kind=''
    if [[ -n ${WAYLAND_DISPLAY-} ]]; then
        case ${WM_NAME-} in
        sway) [[ -n ${SWAYSOCK-} ]] && kind=waybar ;;
        hyprland) [[ -n ${HYPRLAND_INSTANCE_SIGNATURE-} ]] && kind=waybar ;;
        niri) [[ -n ${NIRI_SOCKET-} ]] && kind=waybar ;;
        esac
    fi
    if [[ -z $kind ]]; then
        kind=$(wm_bar_kind) || kind=''
    fi
    case $kind in
    polybar)
        if [[ $status != "active" ]]; then
            echo "%{F#99d3ff}%{u#99d3ff}%{+u}  SB%{u-}%{F-}"
        else
            echo "%{F#55aa55}%{u#55aa55}%{+u}  SB%{u-}%{F-}"
        fi
        ;;
    waybar)
        # для Waybar (sway/hyprland/niri): JSON с Pango-текстом и классом состояния;
        # подчёркивание рисует CSS, а не markup (return-type: json).
        if [[ $status != "active" ]]; then
            printf '%s\n' "{\"text\":\"<span foreground='#99d3ff'>  SB</span>\",\"class\":\"inactive\"}"
        else
            printf '%s\n' "{\"text\":\"<span foreground='#55aa55'>  SB</span>\",\"class\":\"active\"}"
        fi
        ;;
    *)
        if [[ $status != "active" ]]; then
            echo "<span foreground='#99d3ff'> SB</span>"
        else
            echo "<span foreground='#55aa55'> SB</span>"
        fi
        ;;
    esac
    exit 0
fi

if [[ $1 == 'change' ]]; then
    status=$(systemctl is-active sing-box.service)
    if [[ $status != "active" ]]; then
        sudo systemctl start sing-box.service
    else
        sudo systemctl stop sing-box.service
    fi
fi
