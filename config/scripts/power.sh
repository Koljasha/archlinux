#!/usr/bin/env bash

#
# Комбинированный скрипт управления питанием и выхода из оконного менеджера
# Использование:
#   ./power.sh        - показывает меню питания (полное меню)
#   ./power.sh exit   - только выходит из WM (для menu.sh)
#   ./power.sh suspend - увести в сон
#   ./power.sh reboot  - перезагрузить систему
#   ./power.sh poweroff - выключить систему
#

# Функция выхода из оконного менеджера
exit_wm() {
    if [[ -n $(pgrep -x openbox) ]]; then
        openbox --exit
    elif [[ -n $(pgrep -x i3) ]]; then
        i3-msg "exit"
    elif [[ -n $(pgrep -x qtile) ]]; then
        qtile cmd-obj -o cmd -f shutdown
    fi
}

# Если первый аргумент "exit" — просто выходим из WM
if [[ "$1" == "exit" ]]; then
    exit_wm
    exit 0
fi

# Аргументы для menu.sh: действия без показа меню
if [[ "$1" == "suspend" ]]; then
    systemctl -i suspend
    exit 0
fi

if [[ "$1" == "reboot" ]]; then
    systemctl -i reboot
    exit 0
fi

if [[ "$1" == "poweroff" ]]; then
    systemctl -i poweroff
    exit 0
fi

declare -a options=(
    "Exit\0icon\x1fsystem-log-out"
    "Suspend\0icon\x1fsystem-suspend"
    "Reboot\0icon\x1fsystem-reboot"
    "PowerOff\0icon\x1fsystem-shutdown"
)

choice=$(printf '%b\n' "${options[@]}" |
    rofi -dmenu -i -l 2 -p Exit -icon-theme Adwaita)
# | dmenu -b -i -p Exit:`

case $choice in
Exit)
    exit_wm
    ;;
Suspend)
    systemctl -i suspend
    ;;
Reboot)
    systemctl -i reboot
    ;;
PowerOff)
    systemctl -i poweroff
    ;;
*)
    ;;
esac
