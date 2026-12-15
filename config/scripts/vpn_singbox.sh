#!/usr/bin/env bash

#
# показываем и запускаем|останавливаем службу sing-box
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

status=$(systemctl is-active sing-box.service)

if (($# == 0)); then
    case $(wm_bar_kind) in
    polybar)
        if [[ $status != "active" ]]; then
            echo "%{F#99d3ff}%{u#99d3ff}%{+u}  SB%{u-}%{F-}"
        else
            echo "%{F#55aa55}%{u#55aa55}%{+u}  SB%{u-}%{F-}"
        fi
        ;;
    waybar)
        # для Waybar (sway): JSON с Pango-текстом и классом состояния;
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
    if [[ $status != "active" ]]; then
        sudo systemctl start sing-box.service
    else
        sudo systemctl stop sing-box.service
    fi
fi
