#!/usr/bin/env bash

#
# Диспетчер VNC-сессии: wayvnc в Wayland, x11vnc в X11.
# Тип сессии определяем через session-type.sh (logind → сокет → WM).
# Без пароля/аутентификации: только домашняя LAN.
#

set -u

HERE=$(dirname "$(readlink -f "$0")")

if "$HERE/session-type.sh" wayland; then
    # Wayland: только wayvnc; x11vnc в этой сессии не запускаем
    pgrep -u "$UID" -x wayvnc >/dev/null 2>&1 && exit 0
    exec wayvnc 0.0.0.0:5900
else
    # X11: только x11vnc; wayvnc в этой сессии не запускаем
    pgrep -u "$UID" -x x11vnc >/dev/null 2>&1 && exit 0
    exec x11vnc -auth guess -loop -forever -shared -rfbport 5900 -o "${XDG_CACHE_HOME:-$HOME/.cache}/x11vnc.log"
fi
