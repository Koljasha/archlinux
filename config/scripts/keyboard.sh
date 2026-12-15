#!/usr/bin/env bash

#
# показываем и меняем раскладку клавиатуры
#
# WM определяем через wm.sh (WM_NAME — override для тестов).
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm=$(wm_name 2>/dev/null || true)

if [[ $wm == sway ]]; then
    # Sway: активную раскладку отдаёт сам композитор; LED здесь не нужен.
    if [[ $1 == change ]]; then
        swaymsg input type:keyboard xkb_switch_layout next
        exit $?
    fi
    layout=$(swaymsg -t get_inputs | jq -r \
        '[.[] | select(.type=="keyboard") | .xkb_active_layout_name // empty | select(. != "")] | first // ""')
    if [[ -z $layout ]]; then
        # Резерв, если swaymsg не ответил: старый LED-индикатор.
        led=/sys/class/leds/input4::scrolllock/brightness
        if [[ -r $led ]] && [[ $(<"$led") == "1" ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
        exit 0
    fi
    case $layout in
    Russian* | ru | rus) echo 'ru' ;;
    *) echo 'en' ;;
    esac
    exit 0
fi

if [[ $1 != "change" ]]; then
    if [[ "${XDG_SESSION_TYPE:-x11}" == "wayland" ]]; then
        # посмотреть cat /sys/class/leds/input*::scrolllock/brightness
        led=$(cat /sys/class/leds/input4::scrolllock/brightness)
        if [[ $led == '1' ]]; then
            echo 'ru'
        else
            echo 'en'
        fi
    else
        xkb-switch
    fi
else
    # В Wayland раскладка переключается только Alt+Shift (xkb);
    # xkb-switch управляет лишь X11, поэтому клик по индикатору — no-op.
    if [[ "${XDG_SESSION_TYPE:-x11}" != "wayland" ]]; then
        xkb-switch --next
    fi
fi
