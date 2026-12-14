#!/usr/bin/env bash

#
# меню приложений и управления питанием (rofi-dmenu)
# Использование:
#   ./menu.sh   - показать меню
#

HERE=$(dirname "$(readlink -f "$0")")

declare -a options=(
    "Alacritty\0icon\x1fAlacritty"
    "Terminator\0icon\x1fterminator"
    "Browser\0icon\x1ffirefox"
    "Ranger\0icon\x1futilities-terminal"
    "File manager\0icon\x1fsystem-file-manager"
    "──────────────────────\0nonselectable\x1ftrue"
    "Lock\0icon\x1fsystem-lock-screen"
    "──────────────────────\0nonselectable\x1ftrue"
    "Exit WM\0icon\x1fsystem-log-out"
    "Suspend\0icon\x1fsystem-suspend"
    "Reboot\0icon\x1fsystem-reboot"
    "PowerOff\0icon\x1fsystem-shutdown"
)

choice=$(printf '%b\n' "${options[@]}" |
    rofi -dmenu -i -no-custom -show-icons -l 12 -p "Menu: " \
        -icon-theme Adwaita -theme "$HOME/.config/rofi/menu.rasi")

case $choice in
Alacritty)
    "$HERE/shell.sh" alacritty
    ;;
Terminator)
    "$HERE/shell.sh" terminator
    ;;
Browser)
    firefox
    ;;
Ranger)
    alacritty --command ranger
    ;;
"File manager")
    pcmanfm
    ;;
Lock)
    "$HERE/utils.sh" lock
    ;;
"Exit WM")
    "$HERE/power.sh" exit
    ;;
Suspend)
    "$HERE/power.sh" suspend
    ;;
Reboot)
    "$HERE/power.sh" reboot
    ;;
PowerOff)
    "$HERE/power.sh" poweroff
    ;;
*)
    exit 0
    ;;
esac
