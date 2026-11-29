#!/usr/bin/env bash

#
# Проверка: активна ли X11-сессия.
#
# Нужна для X11-only сервисов (clipmenud, clip-mirror): в Wayland-сессии
# qtile тоже работает, но X-буфер обмена там нет.
#
# 0 — X11 (i3, openbox или qtile без WAYLAND_DISPLAY)
# 1 — Wayland или оконный менеджер не найден
#

set -u

pid=$(pgrep -x qtile | head -1)
if [[ -n $pid ]]; then
    ! tr '\0' '\n' <"/proc/$pid/environ" 2>/dev/null | grep -q '^WAYLAND_DISPLAY='
    exit
fi

pgrep -x i3 >/dev/null 2>&1 || pgrep -x openbox >/dev/null 2>&1
