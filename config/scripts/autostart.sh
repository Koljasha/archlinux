#!/usr/bin/env bash

#
# Общий autostart для qtile, i3 и openbox
#
# Использование: autostart.sh qtile|i3|openbox
#
# WM-специфичное (панель, док) выбирается по аргументу, остальное одинаково.
#

wm=${1:-}
case $wm in
qtile | i3 | openbox) ;;
*)
    echo 'Error: Invalid arguments [ qtile | i3 | openbox ]'
    exit 2
    ;;
esac

is_x11() { [ "${XDG_SESSION_TYPE:-x11}" = "x11" ]; }

if is_x11; then
    # Включаем NumLock
    numlockx on &

    # Отключаем скринсейвер Xorg
    xset -dpms &
    xset s off &

    # Отключаем пищалку
    xset -b &
fi

# Агент аутентификации PolicyKit — Gnome
/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 &

# Уведомления
dunst &

# Апплет Bluetooth
blueman-applet &

if is_x11; then
    # Прозрачность
    picom &

    # Чистим gammastep, оставшийся от предыдущей Wayland-сессии
    pkill -x gammastep 2>/dev/null

    # Апплет NetworkManager
    nm-applet &

    # Панель и док — по WM
    case $wm in
    i3)
        ~/.config/polybar/polybar.sh i3 &
        ;;
    openbox)
        ~/.config/polybar/polybar.sh openbox &
        plank &
        ;;
    esac

    # Фоновое изображение
    feh --bg-scale /usr/share/backgrounds/archlinux/simple.png &

    # Меняем цветовую температуру
    /usr/bin/redshift -P -O 4000

    # Перезапускаем clipmenud (обход бага)
    systemctl --user restart clipmenud.service

    # Перезапускаем clip-mirror (обход бага)
    systemctl --user restart clip-mirror.service
else
    # Меняем цветовую температуру (без дублей от прошлой сессии)
    pkill -x gammastep 2>/dev/null
    /usr/bin/gammastep -O 4000 &

    # История буфера обмена Wayland (без дублей при повторном autostart)
    if ! pgrep -u "$UID" -f "wl-paste --watch cliphist store" >/dev/null; then
        wl-paste --watch cliphist store &
    fi

    # Апплет NetworkManager
    nm-applet --indicator &
fi

if is_x11; then
    # Дополнительные привязки
    ~/.config/scripts/xbindkeys.sh &
fi

# Устанавливаем разрешение экрана для VirtualBox
# xrandr -s 1360x768 &
