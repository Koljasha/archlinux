#!/usr/bin/env bash

#
# Общий autostart для qtile, i3, openbox, sway, hyprland и niri
#
# Использование: autostart.sh qtile|i3|openbox|sway|hyprland|niri
#
# WM-специфичное (панель, док) выбирается по аргументу, остальное одинаково:
# X11 — polybar i3/openbox, встроенный бар qtile, Wayland — waybar для sway/hyprland/niri.
#

HERE=$(dirname "$(readlink -f "$0")")
# shellcheck source=wm.sh
source "$HERE/wm.sh"

wm=${1:-}
if ! wm_supported "$wm"; then
    wm_list_str=$(wm_list)
    echo "Error: Invalid arguments [ ${wm_list_str// / | } ]"
    exit 2
fi
export WM_NAME="$wm"

# Возвращает 0 при XDG_SESSION_TYPE=x11 (по умолчанию x11), иначе 1;
# аргументов и побочных эффектов нет.
is_x11() { [ "${XDG_SESSION_TYPE:-x11}" = "x11" ]; }

# В VM (oracle/kvm/qemu/vmware/...) compositing не нужен — picom мешает.
is_vm() { systemd-detect-virt --vm --quiet 2>/dev/null; }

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

    # Прозрачность (не в VM)
    is_vm || picom &

    # Апплет NetworkManager
    nm-applet &

    # Панель и док — по WM
    wm_bar_start

    # Фоновое изображение (случайные обои из WALLPAPER_DIR + кэш пути для локера)
    ~/.config/scripts/setbg.sh &

    # Меняем цветовую температуру
    /usr/bin/redshift -P -O 4000

    # Держим окружение user-менеджера текущей сессией, как WAYLAND_DISPLAY
    # в Wayland-ветке: иначе юниты наследуют stale DISPLAY/XAUTHORITY.
    systemctl --user import-environment DISPLAY XAUTHORITY \
        XDG_CURRENT_DESKTOP XDG_SESSION_TYPE 2>/dev/null || true

    # Перезапускаем clipmenud (обход бага)
    systemctl --user restart clipmenud.service

    # Перезапускаем clip-mirror (обход бага)
    systemctl --user restart clip-mirror.service
else
    # Меняем цветовую температуру
    /usr/bin/gammastep -O 4000 &

    # Qtile Wayland стартует с порядком раскладок us,ru: сбрасываем state
    # keyboard.sh, иначе индикатор после рестарта/смены сессии может врать.
    if [[ $wm == qtile ]]; then
        rm -f "${XDG_RUNTIME_DIR:-/tmp}/qtile-keyboard-layout.order"
    fi

    # История буфера обмена Wayland (без дублей при повторном autostart)
    if ! pgrep -u "$UID" -f "wl-paste --watch cliphist store" >/dev/null; then
        wl-paste --watch cliphist store &
    fi

    # Зеркало CLIPBOARD -> PRIMARY: один юнит на обе сессии, ветку выбирает
    # скрипт; перезапуск — чтобы ветка соответствовала текущей сессии
    # Импорт живого WAYLAND_DISPLAY в user manager: иначе юнит коннектится
    # к stale-сокету прошлой сессии и падает при каждом рестарте.
    systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP \
        XDG_SESSION_TYPE 2>/dev/null || true
    systemctl --user restart clip-mirror.service

    # X11-сервис буфера в Wayland не нужен (его держит X11-ветка)
    systemctl --user stop clipmenud.service

    # Апплет NetworkManager
    nm-applet --indicator &

    # Панель WM (waybar для sway/hyprland/niri, у qtile встроенная — no-op)
    wm_bar_start
fi

# VNC для обеих сессий: тип определяет диспетчер, дубли блокирует pgrep внутри
if [[ -x "$HOME/.config/scripts/vnc-session.sh" ]]; then
    "$HOME/.config/scripts/vnc-session.sh" >/dev/null 2>&1 &
fi
