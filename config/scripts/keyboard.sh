#!/usr/bin/env bash

#
# показываем и меняем раскладку клавиатуры
#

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
