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

# Общие апплеты — в обеих сессиях
#
# Агент аутентификации PolicyKit — Gnome
/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 &

# Уведомления
dunst &

# Апплет Bluetooth
blueman-applet &

# gammastep живёт только в Wayland: убираем остаток от прошлой сессии
pkill -x gammastep 2>/dev/null

if is_x11; then
    # Включаем NumLock
    numlockx on &

    # Отключаем скринсейвер Xorg
    xset -dpms &
    xset s off &

    # Отключаем пищалку
    xset -b &

    # Дополнительные привязки
    ~/.config/scripts/xbindkeys.sh &

    # Прозрачность
    picom &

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

    # Фоновое изображение (стандартные обои) + кэш пути для локера
    feh --bg-scale /usr/share/backgrounds/archlinux/simple.png &
    wallpaper_cache=${XDG_CACHE_HOME:-$HOME/.cache}/last-wallpaper
    mkdir -p "${wallpaper_cache%/*}"
    printf '%s\n' /usr/share/backgrounds/archlinux/simple.png >"$wallpaper_cache"

    # Меняем цветовую температуру
    /usr/bin/redshift -P -O 4000

    # Перезапускаем clipmenud (обход бага)
    systemctl --user restart clipmenud.service

    # Перезапускаем clip-mirror (обход бага)
    systemctl --user restart clip-mirror.service
else
    # Меняем цветовую температуру
    /usr/bin/gammastep -O 4000 &

    # История буфера обмена Wayland (без дублей при повторном autostart)
    if ! pgrep -u "$UID" -f "wl-paste --watch cliphist store" >/dev/null; then
        wl-paste --watch cliphist store &
    fi

    # Перезапускаем зеркало CLIPBOARD -> PRIMARY: ExecCondition юнита
    # проверяется только при старте user-manager, в другую сессию — вручную
    systemctl --user restart clip-mirror-wayland.service

    # X11-сервисы буфера и обоев в Wayland не нужны (их держит X11-ветка)
    systemctl --user stop clipmenud.service clip-mirror.service setbg.service

    # Апплет NetworkManager
    nm-applet --indicator &
fi
