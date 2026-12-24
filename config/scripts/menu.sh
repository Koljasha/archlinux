#!/usr/bin/env bash

#
# меню приложений и управления питанием (rofi-dmenu)
# Использование:
#   ./menu.sh   - показать меню
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

# Wayland: повторный клик по виджету бара закрывает открытое меню; календарь
# перед открытием меню тоже убираем, чтобы не висели два rofi. В X11 поведение
# не меняем — там меню закрывается при клике по бару.
if [[ ${XDG_SESSION_TYPE:-x11} == wayland ]]; then
    wm_user=${USER:-$(id -un)}
    if pgrep -u "$wm_user" -f 'rofi .*menu\.rasi' >/dev/null 2>&1; then
        pkill -u "$wm_user" -f 'rofi .*menu\.rasi' >/dev/null 2>&1 || true
        exit 0
    fi
    pkill -u "$wm_user" -f 'rofi .*cal\.rasi' >/dev/null 2>&1 || true
fi

declare -a options=(
    "Alacritty\0icon\x1fAlacritty"
    "Terminator\0icon\x1fterminator"
    "Browser\0icon\x1ffirefox"
    "Ranger\0icon\x1futilities-terminal"
    "──────────────────────\0nonselectable\x1ftrue"
    "Applications\0icon\x1fapplications-system"
    "──────────────────────\0nonselectable\x1ftrue"
    "Lock\0icon\x1fsystem-lock-screen"
    "──────────────────────\0nonselectable\x1ftrue"
    "Exit WM\0icon\x1fsystem-log-out"
    "Suspend\0icon\x1fsystem-suspend"
    "Reboot\0icon\x1fsystem-reboot"
    "PowerOff\0icon\x1fsystem-shutdown"
)

# В sway/hyprland/niri Waybar через layer-shell учитывает высоту бара
# (exclusive zone): y-offset=0 ставит меню вплотную под бар. В Qtile
# Wayland/X11, i3, openbox берём 25px из menu.rasi (иначе меню залезает на бар).
rofi_extra=()
wm=$(wm_name 2>/dev/null || true)
if [[ ${XDG_SESSION_TYPE:-x11} == wayland ]] &&
    [[ $wm == sway || $wm == hyprland || $wm == niri ]]; then
    rofi_extra=(-theme-str 'window { y-offset: 0px; }')
fi

choice=$(printf '%b\n' "${options[@]}" |
    rofi -dmenu -i -no-custom -show-icons \
        -l 13 -p "Menu: " -icon-theme Adwaita -theme "$HOME/.config/rofi/menu.rasi" \
        "${rofi_extra[@]}")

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
Applications)
    rofi -show drun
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
