#!/usr/bin/env bash

#
# рестарт панели в текущей WM (клавиша W-r)
# polybar в i3/openbox, waybar в sway/hyprland/niri; в qtile — no-op
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm_bar_restart
exit $?
