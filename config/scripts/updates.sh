#!/usr/bin/env bash

#
# показываем обновления в панели
# !!! -> нужно yay -Sy как таймер или cron
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

case $(wm_bar_kind) in
polybar)
    # для Polybar (Openbox, i3wm)
    if (($# == 0)); then
        yay=$(yay -Qu | wc -l)

        if ((yay != 0)); then
            echo "%{F#ffb52a}%{u#ffb52a}%{+u}  $yay Updates%{u-}%{F-}"
        else
            echo "%{F#99d3ff}%{u#99d3ff}%{+u}  No Updates%{u-}%{F-}"
        fi

        exit 0
    fi

    if [[ $1 == 'change' ]]; then
        terminator -x yay -Su --removemake --cleanafter
        wm_bar_refresh_updates
    fi
    ;;
waybar)
    # для Waybar (sway/hyprland/niri): JSON с Pango-текстом и классом; underline рисует CSS
    if (($# == 0)); then
        yay=$(yay -Qu | wc -l)

        if ((yay != 0)); then
            printf '%s\n' "{\"text\":\"<span foreground='#ffb52a'>  $yay Updates</span>\",\"class\":\"updates\"}"
        else
            printf '%s\n' "{\"text\":\"<span foreground='#99d3ff'>  No Updates</span>\",\"class\":\"no-updates\"}"
        fi

        exit 0
    fi

    if [[ $1 == 'change' ]]; then
        terminator -x yay -Su --removemake --cleanafter
        wm_bar_refresh_updates
    fi
    ;;
qtile)
    # для Qtile
    if [[ $1 == 'change' ]]; then
        terminator -x yay -Su --removemake --cleanafter
        wm_bar_refresh_updates
    fi
    ;;
*)
    echo 'Error: unknown window manager' >&2
    exit 2
    ;;
esac
