#!/usr/bin/env bash

#
# Диспетчер VNC-сессии: wayvnc в Wayland, x11vnc в X11.
# Тип сессии определяем через session-type.sh (logind → сокет → WM).
# Без пароля/аутентификации: только домашняя LAN.
#

set -u

HERE=$(dirname "$(readlink -f "$0")")

# Не поднимаем второй экземпляр при повторном autostart
if pgrep -x wayvnc >/dev/null 2>&1 || pgrep -x x11vnc >/dev/null 2>&1; then
    exit 0
fi

if "$HERE/session-type.sh" wayland; then
    exec wayvnc 0.0.0.0:5900
else
    exec x11vnc -auth guess -loop -forever -shared -rfbport 5900 -o "${XDG_CACHE_HOME:-$HOME/.cache}/x11vnc.log"
fi
