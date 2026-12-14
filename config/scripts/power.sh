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

# Действие питания: exit — выход из WM, остальные — systemctl
do_power_action() {
    case "$1" in
    exit)
        exit_wm
        ;;
    suspend)
        systemctl -i suspend
        ;;
    reboot)
        systemctl -i reboot
        ;;
    poweroff)
        systemctl -i poweroff
        ;;
    esac
}

# Аргументы для menu.sh: действия без показа меню
case "$1" in
exit | suspend | reboot | poweroff)
    do_power_action "$1"
    exit 0
    ;;
esac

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
    do_power_action exit
    ;;
Suspend)
    do_power_action suspend
    ;;
Reboot)
    do_power_action reboot
    ;;
PowerOff)
    do_power_action poweroff
    ;;
*)
    ;;
esac
