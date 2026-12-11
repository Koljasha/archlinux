#!/usr/bin/env bash

#
# Проверка: активна ли X11-сессия.
#
# Нужна для X11-only сервисов (clipmenud, clip-mirror, setbg): в Wayland-сессии
# qtile тоже работает, но X-буфера обмена там нет.
#
# 0 — X11 (i3, openbox или qtile)
# 1 — Wayland или сессия не определена
#
# Тип сессии берём у logind: /proc/<qtile>/environ в этой системе читается
# пустым (1402 NUL-байта), поэтому старая проверка по WAYLAND_DISPLAY в environ
# всегда давала «X11» и запускала X11-сервисы прямо в Wayland.
#

set -u

# 1) Авторитетно: тип активной сессии из logind.
sid=$(loginctl show-user "$USER" -p Display --value 2>/dev/null)
if [[ -n ${sid:-} ]]; then
    t=$(loginctl show-session "$sid" -p Type --value 2>/dev/null)
    [[ $t == x11 ]]
    exit
fi

# 2) Фолбэк: сокет Wayland-композитора.
rt=${XDG_RUNTIME_DIR:-}
if [[ -n $rt ]] && compgen -G "$rt/wayland-*" >/dev/null; then
    exit 1
fi

# 3) Фолбэк: запущен ли X11-оконный менеджер.
pgrep -x qtile >/dev/null 2>&1 ||
    pgrep -x i3 >/dev/null 2>&1 ||
    pgrep -x openbox >/dev/null 2>&1
