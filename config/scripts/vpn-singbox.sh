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
    # wm_bar_kind (и wm_name внутри) вызываем один раз, только для вывода.
    kind=$(wm_bar_kind) || kind=''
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
